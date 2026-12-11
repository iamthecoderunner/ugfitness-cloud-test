# UG Fitness development checkpoint

- Branch `development/defense-readiness`. The current checkpoint is the branch HEAD. Use `git log -1 --oneline` for its exact commit.
- Last verified production baseline `01b41110b637d0facaaf3a18ab91cb330e4cc4e8`, deployment run `48658244778`. Earlier rollback reference `7c44cdb3e5b40bdaf43395f683ae8a0ac80acb17`.
- WP01 implemented interactive, target-confirmed recovery of an exact active administrator. Password change and operator audit are one transaction. Current credentials become invalid when the stored password changes. The first candidate deployment requires browser and staff app users to sign in again.
- WP01 verification passed 9 tests with no failures or skips using an ephemeral PostgreSQL 17 container on loopback and fresh synthetic schemas. The suite covers authentication, expiration, roles, recovery, audit rollback and unrelated-account isolation.
- WP02 uses inclusive Manila-local membership dates. Future memberships are pending. An existing open visit can be closed with the member's active card after expiration or account deactivation. Staff can also correct a visit with a recorded reason.
- WP02 adds staff registration, editing, renewal, status filtering and confirmed RFID replacement. Existing member codes and visits are preserved. An explicitly blank date clears that optional bound. The combined backend suite passed 14 tests with no failures or skips. Dashboard script syntax passed. Rendered workflows will be verified in WP04 and WP07.
- WP03 serializes a UID across readers, preserves one open visit per identity, and rejects a permanent-card replacement during an open visit. RFID and manual checkout release a walk-in card in the visit transaction. Unused assignments can be released with a reason. WP03 also adds an index-only migration and a three-second server cooldown that covers repeated scans and manual corrections.
- The combined PostgreSQL suite passed 22 tests with no failures or skips. WP03 tests exercised concurrent scans, concurrent assignment, correction rollback, occupancy, card reuse and visit history. Hardware code was preserved. Validate the stored UID format and index uniqueness before applying the additive migration to any existing database.
- WP04 presents the facility overview, independent refresh states, Manila timestamps, responsive operational tables and temperature and humidity interval averages. The dashboard stops monitoring polls outside the visible Monitoring tab and discards superseded reads following staff actions. The Azure artifact list includes the extracted dashboard assets.
- WP04 verification passed 3 Chromium scenarios using the real app and isolated PostgreSQL, plus 22 backend tests. The browser checks rendered 1350 px and 390 px layouts and exercised alerts, member and walk-in forms, delayed refresh, network recovery and session loss. The first browser run identified a selector ambiguity and a teardown race in the test harness. Both were corrected before the passing run.
- WP05 adds the Android scaffold, aggregate member monitoring and in-memory authenticated staff node monitoring. The explicit remote floor response omits entrance feedback and adds sample age. The floor display's existing response remains compatible.
- WP05 source checkpoint. Eight Flutter API/widget tests passed, Flutter analysis found no issues, and the isolated database confirmed the exact remote and floor response shapes. Android build verification is in progress with Flutter 3.38.6, Dart 3.10.7, Java 21 and Android SDK 36. The local proxy resolved the initial Gradle distribution download failure.
- WP06 adds CSRF protection for cookie writes, hardened browser and API headers, bounded requests, generic database errors, private bootstrap input and validated device data. Card lookup preserves existing compact hex UIDs and refuses ambiguous aliases. The shared device credential rotation runbook is in `docs/security-review.md`.
- WP06 verification passed 26 Python tests and 3 Chromium scenarios with no failures or skips. The tested Python dependency set is pinned, and pip-audit reported no known vulnerabilities. Production controls, the reported device credential exposure and physical verification remain owner actions.
- Next authorized action is WP07 contract and regression verification while Android compilation continues, then WP08 and WP09.
- Open defect. The authenticated alerts response has an `alerts` list while the smoke check also expects `status: "ok"`.
- Owner-reported onboarding and synthetic validation are prior evidence. Physical hardware acceptance, live login recovery, production operation and hosted preview verification remain pending.

## Administrator recovery

An authorized operator can run the reviewed `recover_admin.py` with installed Python dependencies from a private, trusted terminal with access to the intended PostgreSQL server. Supply the application’s actual `DBHOST`, `DBNAME`, `DBPORT` if nondefault, and authorized `DBUSER` and `DBPASSWORD` through the operator's protected environment. The tool uses TLS hostname verification for remote hosts. Use the trusted PostgreSQL CA bundle via `PGSSLROOTCERT` if required by the operator's environment.

```sh
python recover_admin.py --host HOST --database DATABASE --username EXACT_ADMIN_USERNAME
```

Verify the displayed username and account ID, type the displayed target confirmation and enter the new password twice. Confirm sign-in with the new password, record the recovery in the incident record and close the privileged shell. A missing, disabled or non-administrator account requires independent operator investigation. A live deployment of the older `01b4111` application continues to use its original credential lifetime behavior until the replacement is deployed.
