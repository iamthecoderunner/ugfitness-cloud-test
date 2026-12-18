# UG Fitness operations manual

## Gym staff

1. Open the approved HTTPS **UG Control** dashboard. Enter your staff username and password. Use **Sign out** when leaving the workstation. An expired session returns to the sign-in form.
2. Choose **Members → Add member**. Enter the unique member code, name and applicable dates. Enter contact or notes only for an authorized operational purpose. Search by name or code, then use **Edit** or **Renew**. The start and end dates are inclusive in Philippine time. An inactive account stays inactive until staff enable it.
3. Choose **Assign card** on the member's row and record the UID shown by the approved reader procedure. For **Replace card**, close any open visit first. An existing active assignment to the same member is safe to confirm again. Resolve a conflicting assignment with management before using that tag.
4. At entrance, check the recent RFID result. An eligible scan opens a visit. A later scan on the active assigned card closes it, including an already-open member's exit after expiry. Wait past the reader cooldown between intended transitions. For unknown, inactive, expired or ambiguous credentials, check the member and card records before another attempt. Refer the person to the front desk when the display requests it.
5. Choose **Walk-ins**. Register a reusable temporary UID if needed. Enter the walk-in's details and select an available card. Give the card to the guest for entry and collect it at exit. A checkout returns the card to the available pool. To cancel an unused assignment, use **Release** on the matching card and walk-in, then enter the reason in the confirmation. The staff list may have refreshed while a dialog was open.
6. Choose **Monitoring**. Compare estimated occupancy with the current-occupant table and recent activity. Check the refresh times, temperature in °C, relative humidity in %, sample age, history and IoT last-seen values. Choose a history range and open **View recorded intervals** to examine the observed averages in Philippine time. Use **Refresh data** after investigating stale or unavailable values.
7. Review each open alert with the latest sensor sample and device status. Acknowledge it after review. The alert action records staff acknowledgement. Management can open **Settings** from the navigation to adjust approved crowd bands and use the protected audit API to review recent audit entries.
8. Use **Manual checkout** on the affected open visit only after confirming the person has left. Enter an accurate reason and confirm. Check that the visit closes once and that an assigned temporary card returns to the available pool. Route any inconsistent state to the administrator.

Keep member names, UID values, contact details and audit records in authorized staff systems. Open **UG Live** from the floor link on the gym TV and keep the public aggregate view on that screen. It shows estimated occupancy, comfort, connection and generic entrance feedback. [Interface and data definitions](system-reference.md)

## Gym members using Android

1. Install the owner-issued Android build from the approved distribution channel. Confirm version, checksum and signer. The verified Patch 05 review APK uses package `ph.ugfitness.monitor`, supports ARM64 and requires Android API 24 or later. [Android build and signing guide](../flutter_monitor/README.md)
2. Open **UG Monitor**. The **Gym floor** view shows estimated occupancy from recorded open visits, the Low, Moderate or High crowd advisory, temperature in °C and relative humidity in %. Crowd bands are operational thresholds set by authorized management.
3. Check the connection label and sample age separately. A successful connection can display an older sensor sample. A stale-data label means a prior snapshot is still visible. Use the refresh button or pull down to request a new reading. Verify the phone's connection and resume the app after reconnecting.
4. Staff may use the account icon to sign in for node status and the logout icon to return to the member view. Member monitoring requires no staff account.

## System administrator

### Configuration and release

- Verify App Service runtime, HTTPS-only policy and source ZIP build support. Manage `APP_SECRET_KEY`, database settings and `DEVICE_API_KEY` through the approved secret store. Keep the strong signing key stable across routine application releases and handle rotation as an authorized session-revocation operation.
- Confirm PostgreSQL 14 or newer and the selected database and schema. Review the deployed runtime's `DBHOST`, `DBNAME`, `DBUSER`, `DBPASSWORD` and `SSLMODE` privately. Use verified TLS trust and confirm least required database permissions for the application and separate operator checks. Review the node age thresholds and crowd settings documented in the system reference.
- Follow the authorized, exact-tree procedure. Record the verified restore window, recovery timestamp, deployment run and approved prior artifact. Keep application rollback and database restore decisions separately authorized. Use the account recovery utility only for an existing active administrator and only after confirming the exact account and host. [Windows PowerShell owner procedure](windows-owner-execution.md) · [Rehearsal and transition controls](release-rehearsal.md)

### Firmware provisioning and incident response

- Inventory the two installed ESP32 builds and protect their private headers. RFID-01 uses MFRC522 SPI with SCK 18, MISO 19, MOSI 23, SS 5 and RST 22. COMFORT-01 uses SHT31 at I²C address 0x44 with SDA 21 and SCL 22. Use the wiring and voltage approved for the exact boards. The sketches depend on the ESP32 Arduino core, WiFiManager, MFRC522 and Adafruit SHT31 support.
- During an approved preparation window, follow the Windows firmware guide to provision local private headers and per-board setup-password files. The provisioner checks the approved CA fingerprint, and HTTPS on both boards waits for NTP synchronization. [Windows firmware guide](../firmware/README.md)
- Keep the reported working replacement configuration for Patch 05. Confirm the incident retirement evidence and review authorized activity. If a future cutover is required, coordinate both nodes and Azure in a separately approved window. Record approval, change time, interruption and recovery privately. [Rotation and security guide](security-review.md)

### Troubleshooting and maintenance

| Symptom | Authorized actions |
| --- | --- |
| Health works and readiness fails | Verify database host, name, credentials, TLS trust, schema and connection capacity from the approved runtime. Use the read-only preflight and authorized logs. |
| Staff repeatedly sees session expiry | Confirm active status, role, cookie handling and the deployed signing configuration. Review whether password or signing-key changes require a fresh sign-in. Use the audited recovery path for an eligible administrator if necessary. |
| Reader declines a tag | Check reader activity, recorded UID, account status, membership dates, card assignment and the cooldown. Confirm whether a visit was already committed before retrying a tap. |
| Node is stale or offline | Check power, network, time, CA trust, correct node code and credential configuration through the authorized setup. Confirm first new sample or heartbeat and the status change after reconnecting. |
| Dashboard or Android values are old | Check whether the sample age or the client refresh state is old. Confirm node data and service readiness. Refresh, then record evidence if displays disagree after a settled update. |
| Latency increases or requests fail | Separate connection setup, database locks, password verification, dashboard polling and network conditions using approved telemetry. Record time, request mix, status and symptoms without member identifiers. |

Review updates to runtime dependencies, backup retention and data access on the approved maintenance schedule. Record only redacted evidence references in shared capstone materials. [Evidence sheets](technical-evaluation.md)
