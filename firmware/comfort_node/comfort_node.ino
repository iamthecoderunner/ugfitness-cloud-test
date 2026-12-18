#include <Adafruit_SHT31.h>
#include <UGFitnessDevice.h>
#include <Wire.h>

#include "device_private.h"

namespace {
constexpr char COMFORT_API_URL[] = "https://ugfitness-capstone-api-bmghfufsejfbcvfc.japaneast-01.azurewebsites.net/api/comfort-reading";
constexpr char NODE_CODE[] = "COMFORT-01";
constexpr uint32_t SEND_INTERVAL_MS = 15000;

Adafruit_SHT31 sht31;
DeviceNetwork network(DEVICE_API_KEY, DEVICE_ROOT_CA);
uint32_t lastSend = 0;
bool readingDue = true;

void sendReading(float temperatureC, float humidity) {
  char payload[128];
  snprintf(payload, sizeof(payload), "{\"node_code\":\"%s\",\"temperature_c\":%.2f,\"humidity\":%.2f}",
           NODE_CODE, temperatureC, humidity);
  const DeviceReply reply = network.postJson(COMFORT_API_URL, payload);
  if (reply.status == 201) {
    Serial.printf("Comfort reading accepted. %.2f C | %.2f %% RH\n", temperatureC, humidity);
  } else if (reply.status == 401) {
    Serial.println("Comfort reading rejected. Check the device key (HTTP 401).");
  } else if (reply.status > 0) {
    Serial.printf("Comfort reading rejected (HTTP %d).\n", reply.status);
  } else {
    Serial.printf("Comfort connection or response failed (%s).\n", esp_err_to_name(reply.error));
  }
}
}  // namespace

void setup() {
  Serial.begin(115200);
  Serial.printf("%s starting.\n", NODE_CODE);
  Wire.begin(21, 22);
  if (!sht31.begin(0x44)) {
    Serial.println("SHT31 not found at 0x44");
    while (true) delay(1000);
  }

  network.begin("UGFitness-Comfort-Setup", SETUP_PASSWORD);
}

void loop() {
  if (!network.ready()) {
    readingDue = true;
  } else if (readingDue || millis() - lastSend >= SEND_INTERVAL_MS) {
    readingDue = false;
    lastSend = millis();
    const float temperatureC = sht31.readTemperature();
    const float humidity = sht31.readHumidity();
    if (isnan(temperatureC) || isnan(humidity)) {
      Serial.println("Invalid SHT31 reading.");
    } else {
      sendReading(temperatureC, humidity);
    }
  }
  delay(50);
}
