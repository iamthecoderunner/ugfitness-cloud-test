#include "UGFitnessDevice.h"

#include <WiFi.h>
#include <WiFiManager.h>
#include <esp_http_client.h>
#include <esp_sntp.h>

#include <atomic>
#include <cstring>
#include <ctime>

namespace {
constexpr uint32_t RECONNECT_MIN_MS = 5000;
constexpr uint32_t RECONNECT_MAX_MS = 60000;
constexpr uint32_t CLOCK_NOTICE_MS = 30000;
constexpr time_t EARLIEST_VALID_TIME = 1704067200;  // 2024-01-01 UTC
constexpr int HTTP_TIMEOUT_MS = 5000;

// SNTP calls this from the TCP/IP task. Keep the result after the status is read.
std::atomic<bool> clockSynchronized{false};

void onTimeSync(timeval*) {
  clockSynchronized.store(true);
}

bool validClock() {
  return clockSynchronized.load() && time(nullptr) >= EARLIEST_VALID_TIME;
}
}  // namespace

void DeviceNetwork::begin(const char* portalName, const char* portalPassword) {
  WiFi.mode(WIFI_STA);
  {
    WiFiManager manager;
    manager.setDebugOutput(false);
    manager.setConnectTimeout(20);
    manager.setConfigPortalTimeout(180);
    if (!manager.autoConnect(portalName, portalPassword)) {
      Serial.println("Wi-Fi setup ended without a connection. Retrying saved credentials.");
    }
  }
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(false);
  esp_sntp_set_time_sync_notification_cb(onTimeSync);
}

bool DeviceNetwork::ready() {
  const uint32_t now = millis();
  if (WiFi.status() != WL_CONNECTED) {
    if (wifiConnected_) {
      Serial.println("Wi-Fi disconnected.");
      wifiConnected_ = false;
      reconnectDelay_ = 0;
    }
    if (now - lastReconnect_ >= reconnectDelay_) {
      lastReconnect_ = now;
      reconnectDelay_ = reconnectDelay_ == 0 ? RECONNECT_MIN_MS
                                            : min(reconnectDelay_ * 2, RECONNECT_MAX_MS);
      WiFi.reconnect();
      Serial.printf("Wi-Fi reconnect requested. Next attempt in %lu s if needed.\n",
                    static_cast<unsigned long>(reconnectDelay_ / 1000));
    }
    return false;
  }

  if (!wifiConnected_) {
    wifiConnected_ = true;
    clockReady_ = false;
    clockSynchronized.store(false);
    configTime(0, 0, "pool.ntp.org", "time.google.com");
    lastClockNotice_ = now;
    Serial.println("Wi-Fi connected. Waiting for NTP before HTTPS.");
  }

  const bool synchronized = validClock();
  if (synchronized && !clockReady_) {
    Serial.println("NTP clock synchronized. HTTPS ready.");
  } else if (!synchronized && now - lastClockNotice_ >= CLOCK_NOTICE_MS) {
    lastClockNotice_ = now;
    Serial.println("NTP is still unavailable. HTTPS paused until the clock synchronizes.");
  }
  clockReady_ = synchronized;
  return clockReady_;
}

DeviceReply DeviceNetwork::postJson(const char* url, const String& payload,
                                    char* body, size_t bodyCapacity) const {
  DeviceReply reply;
  if (std::strncmp(url, "https://", 8) != 0 || !rootCa_[0]) {
    reply.error = ESP_ERR_INVALID_ARG;
    return reply;
  }
  if (WiFi.status() != WL_CONNECTED || !validClock()) {
    reply.error = ESP_ERR_INVALID_STATE;
    return reply;
  }

  esp_http_client_config_t config = {};
  config.url = url;
  config.cert_pem = rootCa_;
  config.method = HTTP_METHOD_POST;
  config.transport_type = HTTP_TRANSPORT_OVER_SSL;
  config.skip_cert_common_name_check = false;
  config.timeout_ms = HTTP_TIMEOUT_MS;
  config.disable_auto_redirect = true;
  config.max_authorization_retries = -1;

  esp_http_client_handle_t client = esp_http_client_init(&config);
  if (!client) {
    reply.error = ESP_ERR_NO_MEM;
    return reply;
  }

  reply.error = esp_http_client_set_header(client, "Content-Type", "application/json");
  if (reply.error == ESP_OK) {
    reply.error = esp_http_client_set_header(client, "X-Device-Key", apiKey_);
  }
  // The streaming API opens one connection and sends one request. It does not
  // perform redirect or authorization retries or repeat a partial write.
  const int length = payload.length();
  if (reply.error == ESP_OK) {
    reply.error = esp_http_client_open(client, length);
  }
  if (reply.error == ESP_OK && esp_http_client_write(client, payload.c_str(), length) != length) {
    reply.error = ESP_ERR_HTTP_WRITE_DATA;
  }
  if (reply.error == ESP_OK) {
    if (esp_http_client_fetch_headers(client) < 0) {
      reply.error = ESP_ERR_HTTP_FETCH_HEADER;
    } else {
      reply.status = esp_http_client_get_status_code(client);
      if (body && bodyCapacity && reply.status >= 200 && reply.status < 500) {
        const int received = esp_http_client_read(client, body, bodyCapacity);
        if (received > 0 && static_cast<size_t>(received) < bodyCapacity &&
            esp_http_client_is_complete_data_received(client)) {
          reply.bodySize = received;
        }
      }
    }
  }
  esp_http_client_cleanup(client);
  return reply;
}
