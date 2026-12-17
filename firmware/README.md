# ESP32 Patch 03 owner guide for Windows

Use the reviewed `fix/rfid-heartbeat` checkout in a private Windows user folder. Record its full commit and the markings on both ESP32 modules. Use the Arduino IDE **Verify** button during preparation. Upload and key cutover require the owner's approved maintenance window.

## 1. Prepare Arduino IDE

1. Install Arduino IDE 2.x, Git for Windows and the USB serial driver for each board if Windows does not detect its COM port. In Arduino IDE Preferences, add the Espressif package index URL to **Additional boards manager URLs**. [Espressif installation guide](https://docs.espressif.com/projects/arduino-esp32/en/latest/installing.html) · [Espressif package index](https://espressif.github.io/arduino-esp32/package_esp32_index.json)
2. Install **esp32 by Espressif Systems**, version `3.3.13`. Select **ESP32 Dev Module** for the verified classic ESP32 target (`esp32:esp32:esp32`). Confirm the physical module, flash size and partition layout before using those settings. Set **Core Debug Level** to **None** and keep **Erase All Flash Before Sketch Upload** disabled to preserve the saved Wi-Fi profile.
3. Install `WiFiManager` `2.0.17`, `MFRC522` `1.4.12`, `ArduinoJson` `7.4.2`, `Adafruit SHT31 Library` `2.2.2`, and `Adafruit BusIO` `1.17.2` in Library Manager. Check the installed versions after accepting dependency prompts.
4. Copy the repository `firmware\libraries\UGFitnessDevice` folder into the `libraries` subfolder of the sketchbook shown in Arduino IDE Preferences. Replace any older copy with the exact reviewed library and restart the IDE. Open `rfid_node\rfid_node.ino` and `comfort_node\comfort_node.ino` in separate windows.

| Node | Existing connections | API cadence |
| --- | --- | --- |
| RFID-01, MFRC522 | SS GPIO 5, SCK GPIO 18, MOSI GPIO 23, MISO GPIO 19, RST GPIO 22 | First heartbeat when Wi-Fi and NTP are ready, then every 30 seconds. Scans use the registered reader code. |
| COMFORT-01, SHT31 | SDA GPIO 21, SCL GPIO 22, address `0x44` | A sample when ready, then every 15 seconds. |

## 2. Stage both private configurations

Obtain the approved public root certificate for the configured Azure hostname from its issuer through the owner's trusted source. Verify the issuer's published fingerprint or the owner's independently recorded fingerprint. The provisioner checks the hostname with Windows TLS, builds the chain and requires the SHA-256 of the root certificate in that chain. Run it on a trusted network that can reach the Azure hostname with its public chain. **Stop** if the hostname, chain or expected root differs.

From the repository root in Windows PowerShell, use the locally saved certificate. The script prompts for the same replacement `DEVICE_API_KEY` for both boards and generates a different WPA2 setup password for each board. Keep the value in the owner's secret store.

```powershell
$Root = [Security.Cryptography.X509Certificates.X509Certificate2]::new((Resolve-Path '.\ApprovedAzureRoot.cer').Path)
$Hasher = [Security.Cryptography.SHA256]::Create()
try {
    $RootSha256 = [BitConverter]::ToString($Hasher.ComputeHash($Root.RawData)).Replace('-', '')
} finally {
    $Hasher.Dispose()
    $Root.Dispose()
}
& .\firmware\Prepare-Readers.ps1 -ExpectedRootSha256 $RootSha256
```

The script requires the output paths to be ignored by Git. Each sketch receives `device_private.h` and `SETUP-WIFI-PASSWORD.txt`. Use `-Replace` only to intentionally regenerate both configurations. If preparation fails, correct the cause and complete both outputs before compiling or uploading either board. Keep the headers, setup-password files and any compiled images with private settings in owner-only storage. Close any screen sharing and terminal transcripts before the key prompt.

Verify both sketches in Arduino IDE. **Stop** if a build fails, selects an unexpected library or board, or the private headers do not reflect the approved replacement. For a first setup, use the matching `UGFitness-RFID-Setup` or `UGFitness-Comfort-Setup` WPA2 access point and that board's private setup password. Enter the Wi-Fi password only in the local WiFiManager portal. After provisioning, both boards use the saved profile. When an installed board fails to reconnect after a network change, power cycle in an approved window to re-enter the timed setup portal.

## 3. Cut over the device key and upload

These steps document the shared-key release. For the per-node credential rollout and rollback, follow the [Patch 06 transition procedure](../docs/patch06-security-hardening.md).

1. Schedule one window for both boards and agree how staff will record attendance while the reader is unavailable. Stage both verified builds with the same replacement key and record the known-good source and configuration for recovery. Confirm the effective secret source for `DEVICE_API_KEY` privately. The Flask API accepts one shared key at a time.
2. Under separate authorization, replace the effective `DEVICE_API_KEY` through the existing Azure App Service setting or its approved Key Vault reference. Confirm the app has picked up the new secret and health has stabilized. Expect a short gap while both nodes transition.
3. Connect and select one board's COM port at a time. Verify the sketch name and board/port, click **Upload**, then open Serial Monitor at `115200`. Wait for Wi-Fi, `NTP clock synchronized`, and `RFID heartbeat accepted (HTTP 200)` or `Comfort reading accepted`, as appropriate. Label the board with the release reference privately.
4. Check the authenticated dashboard for fresh events from both nodes. If authorized to test the retired key, send a heartbeat for a reserved, unregistered node code and expect HTTP `401`. HTTP `404` means the key passed authentication and the code was unknown. Record only status codes and timestamps. **Stop** if either node is missing, the retired key is accepted, or TLS or device identity is unexpected. Recover by rebuilding the approved firmware with the current valid key and CA or coordinate a fresh replacement through the incident procedure. [Device-key incident response](../docs/security-review.md)

## 4. Record physical acceptance

Use an approved test card and scope in an approved window. Record the firmware commit, board model, observation times and outcomes. Keep card UIDs, member details and credentials out of the record.

| Case | Evidence to record |
| --- | --- |
| Idle and startup | After Wi-Fi and NTP readiness, record the initial accepted heartbeat. Leave RFID-01 idle for **at least 10 minutes**. Observe heartbeats about every 30 seconds, advancing `last_seen_at` in the staff node view or `/api/nodes`, and a settled `ONLINE` status. |
| Registered card | Check in once, confirm one visit and the occupancy change, then present the card again after the 3.5-second cooldown and confirm one checkout. Compare the settled count across the authorized views. |
| Unknown card | Present an unassigned test UID that has no registered credential. Expect the fixed unregistered-card message and no occupancy change. |
| Duplicate protection | Keep the card in the field for at least 10 seconds and verify only one transaction. For a separate trial, tap, remove and re-present the same card within 3.5 seconds. Confirm the repeat does not toggle the visit. Reconcile the visit before continuing. |
| Ambiguous receipt | On an isolated bench, interrupt a response after submitting a test scan. Confirm the reader reports the outcome as unconfirmed and that the server receives no second scan from that presentation. Check the ledger before presenting the card again. |
| Wi-Fi recovery | Interrupt only RFID-01's connection where possible. Observe reconnect attempts using the saved profile, then restore the link. Confirm NTP readiness, a fresh accepted heartbeat and an advancing timestamp without using the setup portal. Verify cards presented while unavailable are only processed on a fresh tap. |
| Restart | Power cycle RFID-01 and confirm saved Wi-Fi, NTP, an initial heartbeat and a subsequent scheduled heartbeat. |
| Comfort continuity | Confirm advancing readings about every 15 seconds during the idle and RFID recovery tests. Restart or interrupt the comfort node in the approved window and record recovery and resumed sampling. Compare temperature and humidity with the approved reference instruments. |

The dashboard defaults are `ONLINE` through 60 seconds and `STALE` through 180 seconds. Check the authorized deployment's effective thresholds through the owner procedure before interpreting a prolonged interruption. On an unconfirmed scan, check the staff ledger and the current visit before presenting the card again. Hold acceptance if any required observation is missing, occupancy disagrees, or a board logs a TLS failure, sensitive value or repeated transaction. [Physical recording sheets](../docs/technical-evaluation.md)

## Verification on the review branch

Both sketches compiled with Arduino CLI `1.3.1`, Espressif `3.3.13`, the library versions above, and `esp32:esp32:esp32:DebugLevel=none` on Linux x86-64. Each build used a synthetic device key, setup password and CA. The compile-only CLI environment reported missing serial and mDNS discovery tools.

| Sketch | Compile result | Program storage | Static RAM |
| --- | --- | ---: | ---: |
| `rfid_node` | Passed | 1,171,738 / 1,310,720 bytes | 48,772 / 327,680 bytes |
| `comfort_node` | Passed | 1,180,274 / 1,310,720 bytes | 49,996 / 327,680 bytes |

Nineteen isolated PostgreSQL-backed RFID and monitoring API tests passed. A host fixture ran the RFID sketch logic with simulated Wi-Fi, time, RFID and HTTP to exercise startup and ten minutes of idle heartbeats, reconnection, scan expiry, suppression of rapid repeats, an unconfirmed scan and private-field redaction. PowerShell 7 on Linux passed the provisioning checks against a loopback TLS server, including hostname and root-fingerprint rejection, paired private outputs and replacement guards. Hardware timing, on-board TLS, sensor continuity and upload are pending the physical acceptance above.
