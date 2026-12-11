# UG Fitness Finished Setup

For the current candidate, use the isolated test and release instructions. [Defense-readiness handover](docs/release-candidate.md)

This package is the completion pass for the capstone system:

- Flask + PostgreSQL cloud backend
- authenticated web dashboard
- role-aware staff/management/admin APIs
- RFID member verification and check-in/out
- reusable temporary RFID workflow for walk-ins
- occupancy and configurable crowd advisory thresholds
- SHT31 temperature/humidity monitoring
- IoT heartbeat / last-seen status
- manual forced checkout with reason + audit log
- Android/Flutter monitoring client source
- ESP32 RFID-01 and COMFORT-01 firmware
- deployment smoke test

## 1. Replace / add these files to your repo

Copy:
- `app.py`
- `init_schema.py`
- `bootstrap_admin.py`
- `smoke_test.py`
- `requirements.txt`
- `.env.example`
- `templates/dashboard.html`
- `firmware/...`
- `flutter_monitor/...`

Do NOT commit `.env` or any real secrets.

## 2. Local database upgrade

From CMD inside the repo:

    py init_schema.py

Point the environment at an isolated PostgreSQL database restored from a current backup before running the script. Verify the target database and record counts before and after the upgrade. The script adds the settings table and default rows. It does not repair existing tables that differ from the checkpoint schema.

## 3. Required environment variables

Keep the existing database variables and rotate the device key because the old key was exposed during debugging.

Add:

    APP_SECRET_KEY=<random secret of at least 32 characters>
    SESSION_COOKIE_SECURE=1

For local HTTP testing only, set:

    SESSION_COOKIE_SECURE=0

For Azure HTTPS, set it back to 1.

## 4. Create the first administrator

    py bootstrap_admin.py

Enter an admin username, full name and a password of at least 10 characters.

## 5. Local test

    py app.py

Open:

    http://127.0.0.1:5000/

Sign in with the admin account.

## 6. Release gate

The existing GitHub Actions workflow deploys a push to main directly to Production. Complete the isolated migration rehearsal and the smoke test before a production push. Before activating the new application, verify the production backup, apply the rehearsed additive migration, configure the production signing key and HTTPS cookies, and confirm administrator access. Verify /api/ready after activation.

## 7. Staging smoke test

In CMD, set BASE_URL to the staging URL and supply the staging test account through SMOKE_USERNAME and SMOKE_PASSWORD. Run:

    py smoke_test.py

The script checks database readiness, anonymous denials, login, and monitoring reads. To include the write check, set DEVICE_API_KEY and SMOKE_NODE_CODE for a dedicated staging node. The heartbeat updates that node's last-seen time.

## 8. Physical IoT

### COMFORT-01
Flash `firmware/comfort_node/comfort_node.ino` to the ESP32 physically connected to SHT31.

Wiring:
- SHT31 VIN -> 3.3V
- GND -> GND
- SDA -> GPIO 21
- SCL -> GPIO 22

Install Arduino libraries:
- WiFiManager by tzapu
- Adafruit SHT31
- Adafruit BusIO

### RFID-01
Flash `firmware/rfid_node/rfid_node.ino` to the separate ESP32 connected to MFRC522.

Wiring:
- SDA/SS -> GPIO 5
- SCK -> GPIO 18
- MOSI -> GPIO 23
- MISO -> GPIO 19
- RST -> GPIO 22
- 3.3V -> 3.3V
- GND -> GND

Install:
- WiFiManager by tzapu
- MFRC522

Run firmware/Prepare-Readers.ps1 from a trusted Windows connection to verify the endpoint certificate and provision both sketches locally using the newly rotated Azure `DEVICE_API_KEY`.

## 9. Temporary card / walk-in workflow

1. Staff registers a reusable temporary RFID UID in the web dashboard.
2. Staff creates a walk-in and assigns an AVAILABLE temporary card.
3. First scan -> walk-in CHECK_IN.
4. Second scan -> CHECK_OUT.
5. On checkout the card automatically becomes AVAILABLE again.

## 10. Crowd thresholds

The schema seeds 5 and 10 only as prototype defaults. They are stored in `system_settings` and are management-configurable. Do not describe those values in the manuscript as gym-approved limits unless the gym/adviser confirms them.

## 11. External gates not verifiable in this package

These still require your environment/hardware:
- Azure environment variables and deployment activation
- real PostgreSQL connection
- real RFID and SHT31 hardware
- clock synchronization and verified TLS handshakes on both physical ESP32 boards
- Flutter/Android signing and Google Play AAB publishing
- final on-site Wi-Fi/power/enclosure setup
