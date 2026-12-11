# UG Fitness release candidate and handover

The candidate covers the Flask and PostgreSQL backend, browser staff operations, gym-floor display, Android monitoring and reproducible regression checks. Review the branch before separately authorizing a production release. Physical acceptance, the reported production login problem and the actual device credential rotation remain owner actions.

## Repository and scope

The repository is `iamthecoderunner/ugfitness-cloud-test`, branch `development/defense-readiness`. The reported last verified production commit is `01b41110b637d0facaaf3a18ab91cb330e4cc4e8` with deployment run `48658244778`. Earlier application rollback reference is `7c44cdb3e5b40bdaf43395f683ae8a0ac80acb17`. See the checkpoint and commit history for the exact candidate revision and evidence. [Development checkpoint](../DEVELOPMENT_STATUS.md)

The review branch has a draft pull request targeting `main`. [Draft PR #1](https://github.com/iamthecoderunner/ugfitness-cloud-test/pull/1)

| Package | Implementation and review | Checkpoint |
| --- | --- | --- |
| WP01 | Target-confirmed administrator recovery, account-preserving update, audit rollback and password-bound credential revocation. | `de471d9` |
| WP02 | Inclusive Philippine membership dates, future status, checkout after expiration, and staff registration, editing, renewal and filtering. | `6cccd32` |
| WP03 | Cross-reader duplicate suppression, serialized assignments, temporary-card reuse and audited correction and release. | `c92c8ee` |
| WP04 | Responsive facility dashboard, meaningful history intervals, explicit staleness and independent visibility-aware refresh groups. | `42b0cab` |
| WP05 | Member and authenticated staff Android views, HTTPS Android scaffold, remote feed and verified Dart bundle. APK packaging remains blocked by Flutter engine repository access. | `1807dff` and the handover Gradle configuration |
| WP06 | CSRF, guarded bootstrap, error and input hardening, dependency pinning and a coordinated device key plan. | `8262488` |
| WP07 | Actual PostgreSQL, Chromium and loopback TLS regression checks, including the alerts response contract. | `1aae00f` |
| WP08 | Technical procedures, proposed criteria and recording sheets for the capstone evaluation. | `ce7936e` |
| WP09 | Reviewable release branch, configuration, migration, recovery, smoke, acceptance and rollback procedures. | Handover commit on the candidate branch |

## Development and verification

Run the candidate in the cloud development workspace against synthetic data. Use Python 3.14, PostgreSQL 17 for the rehearsed test configuration, OpenSSL for the TLS smoke fixture, and Node.js with Playwright and Chromium for rendered tests.

```sh
python3.14 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Set `UG_TEST_DATABASE_URL` privately to an expendable PostgreSQL database named `ugfitness_test`, using an explicit loopback host and port. The tests create and drop their own schemas. Browser and HTTPS fixtures start a separate loopback application on an available port.

```sh
.venv/bin/python -m unittest discover -v
.venv/bin/python -m tests.loopback_smoke
node --test tests/dashboard.test.cjs
```

The rendered checks used Playwright 1.62.1 with headless Chromium. Configure `UG_TEST_CHROMIUM` if the browser is outside `/usr/bin/chromium`. `UG_TEST_PYTHON` selects an alternative prepared interpreter and `UG_TEST_EVIDENCE_DIR` saves screenshots when set. The Android project documents Flutter and SDK setup and the debug build command. [Android build procedure](../flutter_monitor/README.md)

| Verification | Observed result |
| --- | --- |
| Python regression | 32 passed, 0 failed, 0 skipped. This includes 29 isolated PostgreSQL tests and 3 unit tests. |
| HTTPS smoke | 17 passed, 0 failed, 0 skipped. A synthetic node exercised the optional heartbeat on isolated PostgreSQL. |
| Chromium | 4 passed, 0 failed, 0 skipped. Desktop and 390 px layouts, staff workflows, delayed polling and reconnection were exercised. |
| Flutter API and widget tests | 8 passed, 0 failed, 0 skipped. Static analysis reported no issues. |
| Flutter debug bundle | `flutter build bundle --debug --no-pub` passed. |
| Android debug APK | Packaging failed at Gradle `:app:checkDebugAarMetadata` because the Cloud proxy returned HTTP 403 for required Flutter engine Maven artifacts. |
| Python dependency audit | No known vulnerabilities reported for the pinned installed environment. |

The reported onboarding smoke result was 16 of 17. The source showed that the dashboard consumed the `alerts` array and the smoke check required the standard `status: "ok"` field. The candidate returns both and verifies both. The isolated API regression also exercises a populated list and idempotent acknowledgment.

Hosted preview owner verification and physical Android installation remain independent acceptance checks. Chromium renders and tests the actual app over loopback. Android API and widget tests use synthetic HTTP responses and modeled lifecycle events.

## Android packaging blocker

Flutter 3.38.6, Dart 3.10.7, Temurin JDK 21.0.9, Android SDK and Build Tools 36 and Gradle 8.14 reached Android runtime dependency resolution. The workspace proxy denied the Flutter debug embedding and ABI artifact requests for engine revision `78fc3012e45889657f72359b005af7beac47ba3d`. Finish APK packaging on an approved Android build environment with Flutter engine Maven access. [Android build procedure](../flutter_monitor/README.md)

## Database compatibility and release prerequisites

1. Obtain the owner's release authorization and review the draft change set. Confirm the deployed reference, the successful previous workflow and a usable PostgreSQL point-in-time recovery window.
2. Rehearse the additive index migration on an approved isolated copy. The dashboard history buckets require PostgreSQL 14 or newer. The candidate was tested against PostgreSQL 17. Verify the columns and existing open-visit uniqueness indexes, and record the duration and locking observed for index creation.
3. Use read-only preflight counts to detect incompatible existing card assignments and stored aliases. Review any conflicts with the owner before migration or physical use. Preserve record identifiers, visit history and original credentials during the review.

```sql
SELECT current_setting('server_version_num')::int >= 140000 AS supports_history_buckets;

SELECT count(*) AS members_with_multiple_active_cards
FROM (
    SELECT member_id FROM public.rfid_credentials
    WHERE card_type = 'PERMANENT' AND status = 'ACTIVE' AND member_id IS NOT NULL
    GROUP BY member_id HAVING count(*) > 1
) conflicts;

SELECT count(*) AS walkins_with_multiple_assigned_cards
FROM (
    SELECT assigned_walkin_id FROM public.rfid_credentials
    WHERE card_type = 'TEMPORARY' AND status = 'ASSIGNED' AND assigned_walkin_id IS NOT NULL
    GROUP BY assigned_walkin_id HAVING count(*) > 1
) conflicts;

SELECT count(*) AS ambiguous_hex_uids
FROM (
    SELECT replace(uid, ':', '') AS hex_uid FROM public.rfid_credentials
    WHERE replace(uid, ':', '') ~ '^([0-9A-F]{8}|[0-9A-F]{14}|[0-9A-F]{20})$'
    GROUP BY 1 HAVING count(*) > 1
) conflicts;

SELECT count(*) AS inverted_membership_windows
FROM public.members
WHERE membership_start > membership_end;
```

4. Reconcile any stored card outside the supported four-, seven- or ten-byte hardware format in the authorized inventory. A compact hexadecimal UID that has one stored match continues to resolve. A physical UID with two stored aliases requires owner-supervised correction before use.
5. During the authorized window, apply the index-only migration in one transaction with an authorized migration role and the application's schema on the search path. Use a database backup and an approved access path. The production release requires the checked-in migration rather than the new-install schema initializer.

```sh
psql --set ON_ERROR_STOP=on --single-transaction -f migrations/001_operational_indexes.sql
```

6. Verify the Azure HTTPS-only configuration, intended deployment slot and runtime, post-deploy health check, trusted database TLS, `APP_SECRET_KEY`, `DEVICE_API_KEY`, `DBHOST`, `DBNAME`, `DBUSER`, `DBPASSWORD`, `SSLMODE`, and the configured heartbeat age thresholds. Use the secret store and role scopes established for the environment. Verify ingress login throttling before public release. Plan a sign-in refresh for staff because the candidate changes the signed credential payload.
7. Only the authorized owner or release operator should approve promotion to `main` or dispatch the production workflow. Confirm required assets and dependency resolution from the candidate build. The separate historical `cloud_release.py` procedure targets an earlier revision and requires its own review.

## Read-only production smoke

1. Record the authorized workflow run and commit, then verify the staff and floor pages load with their styles and scripts. Confirm `/api/health` and `/api/ready` return HTTP 200.
2. In an anonymous browser context confirm HTTP 401 from `/api/dashboard/live` and `/api/alerts`. Inspect the public floor and remote floor responses for their allowlisted aggregate fields.
3. Use an authorized active staff account to sign in and load live occupancy, device status, comfort samples and alerts. Confirm `/api/alerts` contains `status: "ok"` and an `alerts` array. Compare the settled staff and floor occupancy. Sign out and confirm the staff view requires authentication again.
4. Use reported device timestamps and authorized read-only monitoring during the smoke. Collect physical scan and sensor evidence in the separately authorized acceptance run. Omit staging device heartbeat credentials and flags when using the smoke script for production reads.

## Account recovery

When the owner authorizes recovery, run the reviewed `recover_admin.py` from a private operator terminal with access to the exact application database. If the username is uncertain, an authorized operator can confirm it with a narrow read-only lookup of active administrator IDs and usernames. Supply database configuration through the approved private environment. Use `--host HOST --database DATABASE --username EXACT_ADMIN_USERNAME`, with `--port` when nondefault. Confirm the displayed account ID and target prompt, enter a fresh password twice and verify the deployed login with the recovered account. Record the incident and audit outcome. The candidate revokes pre-recovery credentials when the password changes. The currently deployed baseline requires separate incident judgment for any credentials issued before its replacement. [Recovery details](../DEVELOPMENT_STATUS.md)

## Rollback

1. Record the specific regression, candidate commit and deployment run. Pause promotion and use the prior approved deployment artifact or, with owner authorization, rerun the previously successful workflow run `48658244778` at commit `01b4111`. Confirm the revision in the deployment record. Use `7c44cdb` only after independently confirming the appropriate earlier workflow and required settings.
2. Leave the additive indexes in place for the application rollback. Use a separate approved incident decision for any database restoration. Rehearse any recovery on an isolated copy before applying it to operational data.
3. Verify health, protected staff access, floor privacy, last-seen and comfort readings, and current occupancy after the code rollback. If rolling back to code with the older credential validation following an account incident, coordinate any required signing-key action with the owner. Keep credential rotation and hardware provisioning separate from a code rollback.

## Physical acceptance checklist

- [ ] Verify authorized HTTPS endpoint, both node identities, firmware revision and recent heartbeat.
- [ ] Verify registered, unknown, expired and inactive card behavior with approved fixtures.
- [ ] Observe paired physical check-in and checkout, repeat-tap suppression and venue occupancy consistency.
- [ ] Verify temporary-card assignment, checkout, release and reuse. Check both RFID and reasoned staff correction with approved records.
- [ ] Measure tap-to-server and dashboard synchronization latency using aligned timestamps.
- [ ] Compare temperature and humidity with a calibrated reference and record uncertainty.
- [ ] Exercise disconnected, stale and restored conditions for both ESP32 nodes, the floor display and Android.
- [ ] Verify Android installation, aggregate member data and authenticated staff monitoring on the supported device.
- [ ] Record results and retain redacted evidence for review. [Objective technical evaluation](technical-evaluation.md)

## Remaining owner actions

- Confirm the production administrator account privately and establish live sign-in under the approved recovery procedure.
- Verify the two actual ESP32 boards, the configured RFID pool and the Android installation on the gym's supported device. Exercise physical reader recognition, card cooldown, expired membership, temporary-card checkout and reuse, node stale transitions, sensor comparison and interrupted-network recovery.
- Collect latency and measurement evidence using the technical recording sheets. Obtain adviser acceptance of the plan and numerical targets. Keep the objective outcomes and participant questionnaire evaluation in separate datasets. [Objective technical evaluation](technical-evaluation.md)
- Coordinate the reported device credential exposure, Azure ingress and logging configuration and any key rotation under the owner’s approval. [Security review and rotation plan](security-review.md)

Estimated occupancy depends on recorded check-ins and checkouts. The test database and synthetic sensor results establish software behavior under the exercised conditions. Measure on-site accuracy and actual gym usage during a separately authorized evaluation.
