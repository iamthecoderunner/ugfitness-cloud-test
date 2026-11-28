#include <WiFi.h>
#include "device_private.h"
#include <time.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <WiFiManager.h>
#include <Wire.h>
#include <Adafruit_SHT31.h>

const char* COMFORT_API_URL = "https://ugfitness-capstone-api-bmghfufsejfbcvfc.japaneast-01.azurewebsites.net/api/comfort-reading";
const char* NODE_CODE = "COMFORT-01";
const char* FIRMWARE_VERSION = "1.0-final-demo";

Adafruit_SHT31 sht31 = Adafruit_SHT31();
WiFiManager wm;

const unsigned long SEND_INTERVAL = 15000;
unsigned long lastSend = 0;

bool sendReading(float temperatureC, float humidity) {
  if (WiFi.status() != WL_CONNECTED) return false;

  WiFiClientSecure client;
  client.setCACert(DEVICE_ROOT_CA);

  HTTPClient http;
  if (!http.begin(client, COMFORT_API_URL)) return false;
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Key", DEVICE_API_KEY);

  String payload = "{\"node_code\":\"" + String(NODE_CODE) +
                   "\",\"temperature_c\":" + String(temperatureC, 2) +
                   ",\"humidity\":" + String(humidity, 2) + "}";

  int code = http.POST(payload);
  String response = code > 0 ? http.getString() : http.errorToString(code);
  Serial.printf("%.2f C | %.2f %% RH | HTTP %d\n", temperatureC, humidity, code);

  http.end();
  return code >= 200 && code < 300;
}

void setup() {
  Serial.begin(115200);
  delay(800);

  Wire.begin(21, 22);
  if (!sht31.begin(0x44)) {
    Serial.println("SHT31 not found at 0x44");
    while (true) delay(1000);
  }

  WiFi.mode(WIFI_STA);
  wm.setConnectTimeout(20);
  wm.setConfigPortalTimeout(180);
  if (!wm.autoConnect("UGFitness-Comfort-Setup", SETUP_PASSWORD)) {
    ESP.restart();
  }

  configTime(0, 0, "pool.ntp.org", "time.google.com");
  Serial.println("COMFORT-01 online");
  lastSend = SEND_INTERVAL; // send immediately
}

void loop() {
  if (millis() - lastSend < SEND_INTERVAL) {
    delay(100);
    return;
  }
  lastSend = millis();

  float temperatureC = sht31.readTemperature();
  float humidity = sht31.readHumidity();

  if (isnan(temperatureC) || isnan(humidity)) {
    Serial.println("Invalid SHT31 reading");
    return;
  }

  sendReading(temperatureC, humidity);
}
