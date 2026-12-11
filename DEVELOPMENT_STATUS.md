# UG Fitness development checkpoint

## Review state

- Final QA work is on `review/final-qa` from `09ef8eb`. The review branch is available for inspection as an isolated candidate.
- The hardened development branch is `development/defense-readiness`. Use `git rev-parse HEAD` on the intended branch to record its exact revision.
- The hardening pass starts from `7a5000e` and compares the full change set to reported production baseline `01b41110b637d0facaaf3a18ab91cb330e4cc4e8`. GitHub metadata confirms successful workflow run `48658244778` at that revision. Match it against Azure deployment records before an approved rollback.
- Draft review includes the independent regression review, deployment and rollback instructions, and the consolidated owner checklist. [Draft PR #1](https://github.com/iamthecoderunner/ugfitness-cloud-test/pull/1) · [Release handover](docs/release-candidate.md) · [Owner acceptance](docs/owner-acceptance.md)

## Hardening results

- Admin recovery checks the current row version before changing the password and committing its audit. Regression tests cover a simultaneous password change, password-bound revocation, CSRF and role changes.
- Temporary-card release requires the displayed walk-in ID. Manual checkout serializes against the current and historical RFID cards and prevents an immediate replacement-card tap from reopening the corrected visit. The installed ESP32 sources and wire contract were reviewed against the baseline.
- Idle crowd-band fields follow fresh dashboard data while local edits remain visible. Android clears staff state on confirmed credential expiry even when the public feed fails at the same time.
- `cloud_release.py` provides catalog and backup preflight, explicit migration and deployment confirmations, exact SHA packaging and a request-specific workflow watch. The YAML uses manual dispatch and verifies that the reviewed tree matches `main`. Release commands were exercised with mocks and the migration with isolated PostgreSQL.

## Verification

- 49 Python tests, 26 isolated HTTPS checks, five Chromium scenarios and nine Flutter tests passed. Flutter analysis and Dart debug bundle compilation passed.
- The release ZIP allowlist contains the Flask entry point, requirements, static assets, templates and exact revision marker.
- Built `ugfitness-monitor-debug-9866ff1.apk` from `9866ff18590e638b4d4da4f078353bce7a0f75a0` after Gradle retrieved the pinned Flutter engine Maven artifacts over verified HTTPS. Its SHA-256 is `5215725421e1e82b0a0ad851e88bd37bdd44b018b31e992220f5913b514a082d`.
- The APK verifies with an Android Debug v2 signature. Package `ph.ugfitness.monitor` version `1.0.0` targets API 36, supports API 24 and later, and contains ARM64, ARMv7 and x86-64 libraries. Its manifest requests Internet and a signature-protected receiver permission, with cleartext traffic and app backup disabled. The scan of all 140 APK entries found no private credential files or markers. [Android build and verification](flutter_monitor/README.md)

## Final QA checkpoint

- Confirmed and corrected a concurrent account-deactivation race, missing request correlation when GitHub dispatch was interrupted, and keyboard-focus loss during dashboard polling.
- 54 Python tests passed with isolated PostgreSQL and mocked operator calls. Six rendered Chromium scenarios passed. Ten Flutter API/widget tests and static analysis passed, including a narrow large-text sign-in scenario.
- The HTTPS rehearsal served the exact packaged application revision and passed all 26 checks. The benchmark measured 432 loopback requests with zero unexpected errors over two synthetic history volumes. [QA findings](docs/final-qa.md) · [Rehearsal](docs/release-rehearsal.md) · [Benchmarks](docs/performance-benchmarks.md)
- The owner reports installing the verified debug build and seeing the aggregate monitoring view and staff sign-in screen. Physical staff authentication, background/resume and reconnection still require owner evidence.

## Remaining gates

- Run production preflight and authorization, account recovery if needed, remaining physical device checks, credential rotation and academic acceptance in dependency order. [Owner acceptance checklist](docs/owner-acceptance.md)
