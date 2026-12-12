#include <ArduinoJson.h>
#include <MFRC522.h>
#include <SPI.h>
#include <UGFitnessDevice.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>
#include <freertos/task.h>

#include <atomic>
#include <cstring>

#include "device_private.h"

namespace {
constexpr char RFID_API_URL[] = "https://ugfitness-capstone-api-bmghfufsejfbcvfc.japaneast-01.azurewebsites.net/api/rfid-scan";
constexpr char HEARTBEAT_URL[] = "https://ugfitness-capstone-api-bmghfufsejfbcvfc.japaneast-01.azurewebsites.net/api/node-heartbeat";
constexpr char NODE_CODE[] = "RFID-01";
constexpr char FIRMWARE_VERSION[] = "1.0-patch03";

constexpr uint8_t SS_PIN = 5;
constexpr uint8_t SCK_PIN = 18;
constexpr uint8_t MOSI_PIN = 23;
constexpr uint8_t MISO_PIN = 19;
constexpr uint8_t RST_PIN = 22;

constexpr uint32_t HEARTBEAT_INTERVAL_MS = 30000;
constexpr uint32_t SCAN_COOLDOWN_MS = 3500;
constexpr uint32_t SCAN_MAX_AGE_MS = 2000;

struct Scan {
  uint32_t capturedAt;
  uint8_t size;
  uint8_t uid[10];
};

MFRC522 rfid(SS_PIN, RST_PIN);
DeviceNetwork network(DEVICE_API_KEY, DEVICE_ROOT_CA);
QueueHandle_t pendingScan = nullptr;
std::atomic<bool> scanReady{false};
Scan recentScans[8] = {};
size_t nextRecentScan = 0;

void sendHeartbeat() {
  char payload[96];
  snprintf(payload, sizeof(payload), "{\"node_code\":\"%s\",\"firmware_version\":\"%s\"}",
           NODE_CODE, FIRMWARE_VERSION);
  const DeviceReply reply = network.postJson(HEARTBEAT_URL, payload);
  if (reply.status == 200) {
    Serial.println("RFID heartbeat accepted (HTTP 200).");
  } else if (reply.status == 401) {
    Serial.println("RFID heartbeat rejected. Check the device key (HTTP 401).");
  } else if (reply.status == 404) {
    Serial.println("RFID heartbeat rejected. Verify RFID-01 is registered and enabled (HTTP 404).");
  } else if (reply.status > 0) {
    Serial.printf("RFID heartbeat failed (HTTP %d).\n", reply.status);
  } else {
    Serial.printf("RFID heartbeat connection or response failed (%s).\n", esp_err_to_name(reply.error));
  }
}

const char* transactionOutcome(const DeviceReply& reply, const char* body) {
  JsonDocument filter;
  filter["status"] = true;
  filter["result"] = true;
  JsonDocument result;
  if (reply.bodySize && deserializeJson(result, body, reply.bodySize,
                                        DeserializationOption::Filter(filter),
                                        DeserializationOption::NestingLimit(6))) {
    return nullptr;
  }

  const char* status = result["status"] | "";
  const char* code = result["result"] | "";
  if (reply.status == 200) {
    if (strcmp(status, "ignored") == 0) return "RFID scan ignored by the server. No change to the visit.";
    if (strcmp(status, "ok") != 0) return nullptr;
    if (strcmp(code, "CHECK_IN") == 0) return "RFID check-in accepted.";
    if (strcmp(code, "CHECK_OUT") == 0) return "RFID checkout accepted.";
  }
  if (reply.status == 401) return "RFID scan rejected. Check the device key (HTTP 401).";
  if (reply.status == 400) return "RFID scan rejected. Check the reader configuration (HTTP 400).";
  if (reply.status == 403) {
    if (strcmp(code, "CARD_INACTIVE") == 0) return "RFID scan rejected. Card inactive.";
    if (strcmp(code, "MEMBER_EXPIRED") == 0) return "RFID scan rejected. Membership expired.";
    if (strcmp(code, "MEMBER_INACTIVE") == 0) return "RFID scan rejected. Membership inactive or pending.";
    return "RFID access denied. Check that the reader is enabled (HTTP 403).";
  }
  if (reply.status == 404) {
    if (strcmp(code, "UNKNOWN_CARD") == 0) return "RFID scan rejected. Card is unregistered.";
    return "RFID scan rejected. Reader or record unavailable (HTTP 404).";
  }
  if (reply.status == 409) {
    if (strcmp(code, "TEMP_CARD_UNASSIGNED") == 0) return "RFID scan rejected. Temporary card is unassigned.";
    return "RFID scan rejected. Ask staff to review the card assignment (HTTP 409).";
  }
  return nullptr;
}

void sendScan(const Scan& scan) {
  constexpr char HEX_DIGITS[] = "0123456789ABCDEF";
  char uid[sizeof(scan.uid) * 3];
  size_t length = 0;
  for (uint8_t index = 0; index < scan.size; ++index) {
    if (index) uid[length++] = ':';
    uid[length++] = HEX_DIGITS[scan.uid[index] >> 4];
    uid[length++] = HEX_DIGITS[scan.uid[index] & 0x0F];
  }
  uid[length] = '\0';

  char payload[80];
  snprintf(payload, sizeof(payload), "{\"node_code\":\"%s\",\"uid\":\"%s\"}", NODE_CODE, uid);
  char body[2049];
  const DeviceReply reply = network.postJson(RFID_API_URL, payload, body, sizeof(body));
  const char* outcome = transactionOutcome(reply, body);
  if (outcome) {
    Serial.println(outcome);
    return;
  }
  if (reply.status > 0) {
    Serial.printf("RFID outcome unconfirmed (HTTP %d). Check with staff before tapping again.\n", reply.status);
  } else {
    Serial.printf("RFID outcome unconfirmed (%s). Check with staff before tapping again.\n",
                  esp_err_to_name(reply.error));
  }
}

void serviceNetwork(void*) {
  bool heartbeatDue = true;
  uint32_t lastHeartbeat = 0;
  for (;;) {
    const bool ready = network.ready();
    scanReady.store(ready);
    if (!ready) {
      heartbeatDue = true;
    } else if (heartbeatDue || millis() - lastHeartbeat >= HEARTBEAT_INTERVAL_MS) {
      heartbeatDue = false;
      lastHeartbeat = millis();
      sendHeartbeat();
    }

    Scan scan;
    // Keep the mailbox occupied during the request. A second card must be presented again.
    if (xQueuePeek(pendingScan, &scan, pdMS_TO_TICKS(25)) == pdTRUE) {
      if (!network.ready() || millis() - scan.capturedAt >= SCAN_MAX_AGE_MS) {
        Serial.println("RFID scan was not sent. Wait for the reader to be ready, then present the card again.");
      } else {
        sendScan(scan);
      }
      xQueueReceive(pendingScan, &scan, 0);
    }
  }
}

void pollReader() {
  if (!rfid.PICC_IsNewCardPresent() || !rfid.PICC_ReadCardSerial()) return;

  Scan scan{};
  scan.capturedAt = millis();
  scan.size = rfid.uid.size;
  if (scan.size <= sizeof(scan.uid)) memcpy(scan.uid, rfid.uid.uidByte, scan.size);
  rfid.PICC_HaltA();
  rfid.PCD_StopCrypto1();

  if (scan.size != 4 && scan.size != 7 && scan.size != 10) {
    Serial.println("RFID scan ignored. Unsupported card UID length.");
    return;
  }
  for (const Scan& previous : recentScans) {
    if (previous.size == scan.size && scan.capturedAt - previous.capturedAt < SCAN_COOLDOWN_MS &&
        memcmp(previous.uid, scan.uid, scan.size) == 0) {
      Serial.println("RFID scan ignored. Same card was presented recently.");
      return;
    }
  }
  if (!scanReady.load()) {
    Serial.println("RFID scan was not sent. Wi-Fi or NTP is unavailable.");
    return;
  }
  if (xQueueSend(pendingScan, &scan, 0) != pdTRUE) {
    Serial.println("RFID scan was not sent. Reader busy. Present the card again after the previous outcome.");
    return;
  }
  recentScans[nextRecentScan] = scan;
  nextRecentScan = (nextRecentScan + 1) % (sizeof(recentScans) / sizeof(recentScans[0]));
}
}  // namespace

void setup() {
  Serial.begin(115200);
  Serial.printf("%s firmware %s starting.\n", NODE_CODE, FIRMWARE_VERSION);
  SPI.begin(SCK_PIN, MISO_PIN, MOSI_PIN, SS_PIN);
  rfid.PCD_Init();
  rfid.PCD_AntennaOn();

  network.begin("UGFitness-RFID-Setup", SETUP_PASSWORD);
  pendingScan = xQueueCreate(1, sizeof(Scan));
  if (!pendingScan || xTaskCreate(serviceNetwork, "rfid_network", 12288, nullptr, 1, nullptr) != pdPASS) {
    if (pendingScan) vQueueDelete(pendingScan);
    pendingScan = nullptr;
    Serial.println("RFID network task could not start. Restart the reader and investigate if it recurs.");
  }
}

void loop() {
  if (pendingScan) pollReader();
  delay(20);
}
