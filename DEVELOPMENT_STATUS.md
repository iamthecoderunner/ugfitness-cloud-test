# UG Fitness development checkpoint

## Review state

- Branch `development/defense-readiness`. Use `git rev-parse HEAD` for the exact reviewed revision.
- The hardening pass starts from `7a5000e` and compares the full change set to reported production baseline `01b41110b637d0facaaf3a18ab91cb330e4cc4e8`. Reported rollback workflow run `48658244778` still requires owner confirmation against Azure deployment records.
- Draft review includes the independent regression review, deployment and rollback instructions, and the consolidated owner checklist. [Draft PR #1](https://github.com/iamthecoderunner/ugfitness-cloud-test/pull/1) · [Release handover](docs/release-candidate.md) · [Owner acceptance](docs/owner-acceptance.md)

## Hardening results

- Admin recovery checks the current row version before changing the password and committing its audit. Regression tests cover a simultaneous password change, password-bound revocation, CSRF and role changes.
- Temporary-card release requires the displayed walk-in ID. Manual checkout serializes against the current and historical RFID cards and prevents an immediate replacement-card tap from reopening the corrected visit. The installed ESP32 sources and wire contract were reviewed against the baseline.
- Idle crowd-band fields follow fresh dashboard data while local edits remain visible. Android clears staff state on confirmed credential expiry even when the public feed fails at the same time.
- `cloud_release.py` provides catalog and backup preflight, explicit migration and deployment confirmations, exact SHA packaging and a request-specific workflow watch. The YAML uses manual dispatch and verifies that the reviewed tree matches `main`. Release commands were exercised with mocks and the migration with isolated PostgreSQL.

## Verification

- 49 Python tests, 26 isolated HTTPS checks, five Chromium scenarios and nine Flutter tests passed. Flutter analysis and Dart debug bundle compilation passed.
- The release ZIP allowlist contains the Flask entry point, requirements, static assets, templates and exact revision marker.
- The Android source identifies `ph.ugfitness.monitor`, declares Internet access and disables cleartext traffic. The reviewed Dart sources and generated bundle passed credential-marker checks. Native package identity and signing verification await the APK.

## Remaining gates

- APK packaging remains blocked at `:app:checkDebugAarMetadata`. The current enforced Cloud policy denies `storage.googleapis.com`, and the prepared cache lacks engine Maven revision `1.0.0-78fc3012e45889657f72359b005af7beac47ba3d`. The requested permission confirmation did not complete. The owner can add the exact hostname under **Network access → Restricted → Allowed hosts** and retain **Package managers**. [Android build and verification](flutter_monitor/README.md)
- Run production preflight and authorization, account recovery if needed, APK installation, physical device checks, credential rotation and academic acceptance in dependency order. [Owner acceptance checklist](docs/owner-acceptance.md)
