#include <WiFi.h>
#include "device_private.h"
#include <time.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <WiFiManager.h>
#include <SPI.h>
#include <MFRC522.h>

const char* RFID_API_URL = "https://ugfitness-capstone-api-bmghfufsejfbcvfc.japaneast-01.azurewebsites.net/api/rfid-scan";
const char* HEARTBEAT_URL = "https://ugfitness-capstone-api-bmghfufsejfbcvfc.japaneast-01.azurewebsites.net/api/node-heartbeat";
const char* NODE_CODE = "RFID-01";
const char* FIRMWARE_VERSION = "1.0-final-demo";

#define SS_PIN 5
#define RST_PIN 22

MFRC522 rfid(SS_PIN, RST_PIN);
WiFiManager wm;

unsigned long lastHeartbeatTime = 0;
const unsigned long HEARTBEAT_INTERVAL = 30000;
unsigned long lastScanTime = 0;
const unsigned long SCAN_COOLDOWN = 3500;
String lastUID = "";

String uidString(MFRC522::Uid *uid) {
  String s = "";
  for (byte i = 0; i < uid->size; i++) {
    if (i) s += ":";
    if (uid->uidByte[i] < 0x10) s += "0";
    s += String(uid->uidByte[i], HEX);
  }
  s.toUpperCase();
  return s;
}

bool postJson(const char* url, const String& payload, String& response) {
  if (WiFi.status() != WL_CONNECTED) return false;
  WiFiClientSecure client;
  client.setCACert(DEVICE_ROOT_CA);
  HTTPClient http;
  if (!http.begin(client, url)) return false;
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Key", DEVICE_API_KEY);
  int code = http.POST(payload);
  response = code > 0 ? http.getString() : http.errorToString(code);
  Serial.printf("HTTP %d\n", code);
  http.end();
  return code >= 200 && code < 300;
}

void sendHeartbeat() {
  String response;
  String payload = "{\"node_code\":\"" + String(NODE_CODE) +
                   "\",\"firmware_version\":\"" + String(FIRMWARE_VERSION) + "\"}";
  postJson(HEARTBEAT_URL, payload, response);
}

void sendScan(const String& uid) {
  String response;
  String payload = "{\"node_code\":\"" + String(NODE_CODE) +
                   "\",\"uid\":\"" + uid + "\"}";

  postJson(RFID_API_URL, payload, response);
}

void setup() {
  Serial.begin(115200);
  delay(800);
  SPI.begin(18, 19, 23, 5);
  rfid.PCD_Init();
  rfid.PCD_AntennaOn();

  WiFi.mode(WIFI_STA);
  wm.setConnectTimeout(20);
  wm.setConfigPortalTimeout(180);
  if (!wm.autoConnect("UGFitness-RFID-Setup", SETUP_PASSWORD)) {
    ESP.restart();
  }

  configTime(0, 0, "pool.ntp.org", "time.google.com");
  Serial.println("RFID-01 online");
  sendHeartbeat();
  lastHeartbeatTime = millis();
}

void loop() {
  if (millis() - lastHeartbeatTime >= HEARTBEAT_INTERVAL) {
    lastHeartbeatTime = millis();
    sendHeartbeat();
  }

  if (!rfid.PICC_IsNewCardPresent() || !rfid.PICC_ReadCardSerial()) {
    delay(50);
    return;
  }

  String uid = uidString(&rfid.uid);
  unsigned long now = millis();
  if (uid == lastUID && now - lastScanTime < SCAN_COOLDOWN) {
    delay(150);
    return;
  }
  lastUID = uid;
  lastScanTime = now;
  sendScan(uid);
  rfid.PCD_StopCrypto1();
  delay(500);
}
