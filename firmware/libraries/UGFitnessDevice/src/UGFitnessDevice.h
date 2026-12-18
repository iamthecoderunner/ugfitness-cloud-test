#pragma once

#include <Arduino.h>
#include <esp_err.h>

struct DeviceReply {
  int status = 0;
  esp_err_t error = ESP_OK;
  size_t bodySize = 0;
};

class DeviceNetwork {
 public:
  DeviceNetwork(const char* apiKey, const char* rootCa)
      : apiKey_(apiKey), rootCa_(rootCa) {}

  void begin(const char* portalName, const char* portalPassword);
  bool ready();
  DeviceReply postJson(const char* url, const String& payload,
                       char* body = nullptr, size_t bodyCapacity = 0) const;

 private:
  const char* apiKey_;
  const char* rootCa_;
  bool wifiConnected_ = false;
  bool clockReady_ = false;
  uint32_t lastReconnect_ = 0;
  uint32_t reconnectDelay_ = 0;
  uint32_t lastClockNotice_ = 0;
};
