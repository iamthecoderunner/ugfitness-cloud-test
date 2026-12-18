# UG Fitness development checkpoint

## Patch 06A release-control review

- `security/production-hardening` continues from `359d5f17a2cd9f59b02502a3162fb51359715efa`. The guarded helper verifies migration 002 and effective application-role privileges in a read-only transaction before dispatch. Migration and deployment require separate owner approval. [Windows owner execution guide](docs/windows-owner-execution.md)
- The 44 focused release, migration and authentication tests passed using isolated PostgreSQL 17.12. PowerShell parsed 14 command blocks, and the owner migration block passed an isolated transaction rehearsal. App Service trust remains an owner acceptance check.
- The current production revision `3343ac275e4261a7c14548ea0715973ae3d5355d` has two separately identified archives. The owner-recovered original from run `48972522411` has SHA-256 `9ee81bfe6b816fdf582e6730a9cde633e313fd97613ff04dfb3fd8424c558610`. The isolated rehearsal has SHA-256 `885bb52b5195efbfe999bf976ccca7970dfa085adb72ffc5dae48cbec315b70e`. [Rollback evidence](docs/release-rehearsal.md)

## Patch 06 production security hardening

- `security/production-hardening` starts at `d54b090668608639a270d3828bd5aeab6b768442`. The application requires PostgreSQL server certificate and hostname verification. Five focused checks passed against PostgreSQL 17 and a local test CA. [Trust configuration](docs/patch06-security-hardening.md)
- Device keys are bound to the submitted node and its registered operations. Legacy access requires a named transition list. The 28 device, monitoring and RFID regressions passed on the isolated database. [Credential transition and rollback](docs/patch06-security-hardening.md#device-credentials-and-transition)
- PostgreSQL migration 002 adds expiring failed sign-in counters for all application workers. Staff receive consistent temporary-limit feedback on web and Android. Isolated tests verified two independent worker processes, expiry, session continuity and transactional migration. [Release and recovery gates](docs/patch06-security-hardening.md#owner-release-and-recovery-gates)
- The integrated regression run passed 76 Python tests, 12 Chromium scenarios and 14 Flutter tests with clean analysis. The isolated rollback rehearsal ZIP retains SHA-256 `885bb52b5195efbfe999bf976ccca7970dfa085adb72ffc5dae48cbec315b70e`.

## Patch 05C acceptance review

- `fix/patch05c-acceptance` starts at `7160ce7`. Android staff can interpret the effective advisories for a fresh reading when the Environment Sensor is reporting online. The interfaces qualify recorded occupancy and environmental readings during a device interruption even when the backend is connected. [Reporting and API notes](docs/patch05c-contextual-insights.md)
- Recorded attendance shows completed-day bars, member and walk-in breakdowns, the highest recorded completed-day count, and today's partial count. Environmental charts give each statistic a label and report observed interval coverage. The floor displays guidance alongside occupancy, and narrow device rows keep the status badges intact.
- The isolated review passed 58 Python tests, 11 Chromium scenarios and 13 Flutter tests with clean analysis. Eight sampled browser views reported zero axe violations and zero incomplete checks. The floor fit 1280 × 720, and keyboard focus entered the workspace at 320 CSS px with 200% text. Captures and regressions used synthetic fixtures.

## Patch 05C contextual insights review

- `fix/patch05c-contextual-insights` starts at `5ee9873`. Staff Dashboard explains crowd conditions, advisory thresholds, device interruptions and retained readings. The floor display and UG Monitor use their existing aggregate feeds for member guidance. Recorded attendance shows seven completed Manila dates and today's partial check-in count separately.
- Environmental charts preserve observed intervals and gaps. They show active advisory settings, coverage, sample counts, and descriptive comparisons between the earlier and later halves of the selected window. The new data stays in authenticated staff responses. [Data sources, rules and additive API fields](docs/patch05c-contextual-insights.md)
- The isolated review passed 58 Python tests, 10 Chromium scenarios and 12 Flutter tests with clean analysis. Six sampled browser views reported zero axe violations or incomplete checks. The TV layout fit 1280 × 720, and both chart axes fit at 320 CSS px with 200% text. Twenty authenticated requests against 50,000 synthetic visits completed successfully.

## Patch 05B terminology and layout review

- `fix/patch05b-user-facing-terminology` starts at `9366ba8`. Staff Dashboard summarizes reporting devices and occupancy, with relative last-seen times and explicit labels for retained values. The public floor and Android member views give occupancy, Crowd Level and Indoor Conditions more prominence. UG Monitor shows Staff sign in on the member screen.
- The isolated review passed 56 Python tests, nine Chromium scenarios and 12 Flutter tests with clean analysis. Six browser views reported zero axe violations and zero incomplete checks. The TV layout fit 1280 × 720, and the staff view reflowed at 320 CSS px with 200% text. The paired web and Android captures use synthetic data.
- The Defense administrator display-name procedure was rehearsed against an isolated database, including a stale row version, exact account matching and audit entry creation. [Display-name procedure](docs/defense-admin-display-name.md)

## Patch 05A visual review

- `fix/patch05a-visual-refinement` starts at `9cd72d2`. The Industrial Performance overview places IoT health and open alerts above the fold at 1280 × 720 and 390 × 844. Staff tables show denser rows and preserve labeled controls. UG Control and UG Monitor mark retained sensor readings beside the values, and UG Monitor gives the current crowd advisory a clearer visual hierarchy.
- The paired Chromium renders used disposable PostgreSQL schemas with synthetic fixtures. Across six sampled views, clipped table cells accounted for 37 incomplete axe contrast checks before the change. The revised views reported zero incomplete checks and zero violations. Both history plots kept their axis labels within bounds at 1440, 768 and 390 CSS px and at 320 CSS px with 200% text.
- Nine Chromium scenarios, six isolated monitoring regressions and 12 Flutter tests passed. Flutter analysis reported zero issues. The review ZIP contains the paired browser and Flutter widget captures and the measured browser results.

## Patch 05 integrated defense candidate

- `release/integrated-defense-candidate` integrates Patch 03 at `22c7d68292ea001b1f6253a8a218c6e867c44344` and Patch 04 at `e7967f7e9bf91027b7e7db228c3c7201873a041d`. Their shared baseline `6a76bc758f792a66716bb169f9876b05bdd88ff4` has the same tree as owner-reported production release `3343ac275e4261a7c14548ea0715973ae3d5355d`.
- Patch 03 and Patch 04 changed 11 and 27 files respectively. The merge preserves both parents and reconciles their checkpoint notes in this file.
- The owner reports private secure provisioning and uploads on both ESP32 nodes. RFID-01 returned HTTP 200 for two reported heartbeats and COMFORT-01 reported an accepted sample of 26.61 °C and 46.98% RH. Physical reliability, sensor accuracy, authorization and academic evaluation require separate acceptance evidence.
- The runtime checkpoint `7b9c7d33a8b33f989038d95abd3e6173c6c23df1` passed 56 Python tests, eight Chromium scenarios, 26 isolated HTTPS checks, and 11 Flutter tests with clean analysis. It updates the integrated branch and rollback checks, retains two-decimal history table values, and adds targeted coverage. The integrated review's 21 browser renders and 432-request isolated benchmark are recorded in the handoff. [Regression results](docs/release-candidate.md) · [Security audit](docs/security-review.md) · [Benchmark report](docs/performance-benchmarks.md)
- The integrated checkpoint produced `ug-monitor-patch05-arm64-debug.apk`, package `ph.ugfitness.monitor` version 1.0.0 (2001), minimum API 24, target API 36. Android Debug v2, manifest, archive and credential-marker checks passed. SHA-256 `3c3d1cf90de620c51e56b2762e35338245ad5bb328822121ed199e415f87b3da`. [Android build and owner signing procedure](flutter_monitor/README.md)
- The prior deploy run `48972522411` packaged `3343ac2` from the matching `main` tree. The retained local rehearsal ZIP and its independent reconstruction matched SHA-256 `885bb52b5195efbfe999bf976ccca7970dfa085adb72ffc5dae48cbec315b70e`. Use the integration draft for the exact candidate and the owner checklist for remaining gates. [Release rehearsal and rollback](docs/release-rehearsal.md) · [Owner checklist](docs/owner-acceptance.md)

## Patch 04 product identity review

- `design/ugfitness-product-identity` starts from verified `main` at `6a76bc758f792a66716bb169f9876b05bdd88ff4`. Its starting tree matches the deployed release `3343ac275e4261a7c14548ea0715973ae3d5355d`. The owner reports 24 passed production smoke checks and one intentionally skipped heartbeat check at that deployed release.
- Three rendered design directions informed the Industrial Performance direction. UG Control, UG Live and UG Monitor share the proposed near-black and lime identity. Browser history uses recorded interval averages with visible gaps and a table alternative. The advisory uses the current management-configured bands for estimated occupancy.
- Deployment packaging includes the two new stylesheets and continues to build the prior revision. Patch 03 firmware remains available separately at `22c7d68292ea001b1f6253a8a218c6e867c44344`. The owner reports authenticated transmissions from both updated devices and ongoing physical acceptance.
- Candidate code at `1179e6ac5f3d57fdaed9e8f5ed5730fb96e1c621` passed 54 Python tests, seven Chromium scenarios and 26 isolated HTTPS smoke checks. Flutter analysis and all 11 tests passed. The verified UG Monitor ARM64 APK uses Android Debug signing and has SHA-256 `60aaf1b53213618e851874676522be33a2252cdeaaabd6a4aa028349a8382b2f`. [Draft PR #2](https://github.com/iamthecoderunner/ugfitness-cloud-test/pull/2)
- See the design evaluation, actual verification and owner acceptance gates. [Design and tokens](docs/patch04-design.md) · [Verification and limitations](docs/patch04-verification.md) · [Owner checklist](docs/patch04-owner-review.md)

## Patch 03 ESP32 review checkpoint

- `fix/rfid-heartbeat` starts at verified `main` commit `6a76bc758f792a66716bb169f9876b05bdd88ff4`, whose tree matches the deployed `3343ac275e4261a7c14548ea0715973ae3d5355d`. The owner reports 24 passed production checks, zero failed and one device-heartbeat check intentionally skipped.
- RFID-01 attempts a startup heartbeat after Wi-Fi and NTP and continues every 30 seconds during inactivity. The reader suppresses rapid repeat taps and sends each accepted scan once. Both sketches share verified HTTPS and saved-profile reconnection. COMFORT-01 retains 15-second sampling.
- Both sketches compiled for the classic ESP32 with synthetic credentials. Nineteen isolated device API tests and a simulated RFID schedule and privacy check passed. The separate owner window covers both uploads, credential rotation and physical acceptance. [Windows firmware guide and build measurements](firmware/README.md)

## Final consolidated release checkpoint

- `development/defense-readiness` fast-forwarded from `09ef8eb65b73039ba5b8baf508bd97b7bff3d4c9` to the reviewed QA checkpoint `499c5dc32ad9575ab50eb3dbfc54b8d69db28b0a`. The follow-up documentation commit contains the consolidated owner procedure. Use `git rev-parse HEAD` on the development branch and match the full SHA in Draft PR #1.
- The hardening pass starts from `7a5000e` and compares the full change set to reported production baseline `01b41110b637d0facaaf3a18ab91cb330e4cc4e8`. GitHub metadata confirms successful workflow run `48658244778` at that revision. Match it against Azure deployment records before an approved rollback.
- The development branch is consolidated for review. The owner guide covers read-only preflight, exact-account recovery, workflow transition, authorized deployment and physical acceptance. [Draft PR #1](https://github.com/iamthecoderunner/ugfitness-cloud-test/pull/1) · [Windows PowerShell owner execution guide](docs/windows-owner-execution.md) · [Owner acceptance](docs/owner-acceptance.md)

## Hardening results

- Admin recovery checks the current row version before changing the password and committing its audit. Regression tests cover a simultaneous password change, password-bound revocation, CSRF and role changes.
- Temporary-card release requires the displayed walk-in ID. Manual checkout serializes against the current and historical RFID cards and prevents an immediate replacement-card tap from reopening the corrected visit. The installed ESP32 sources and wire contract were reviewed against the baseline.
- Idle crowd-band fields follow fresh dashboard data while local edits remain visible. Android clears staff state on confirmed credential expiry even when the public feed fails at the same time.
- `cloud_release.py` provides catalog and backup preflight, explicit migration and deployment confirmations, exact SHA packaging and a request-specific workflow watch. The YAML uses manual dispatch and verifies that the reviewed tree matches `main`. Release commands were exercised with mocks and the migration with isolated PostgreSQL.

## Earlier hardening and Android evidence

- 49 Python tests, 26 isolated HTTPS checks, five Chromium scenarios and nine Flutter tests passed. Flutter analysis and Dart debug bundle compilation passed.
- The release ZIP allowlist contains the Flask entry point, requirements, static assets, templates and exact revision marker.
- Built `ugfitness-monitor-debug-9866ff1.apk` from `9866ff18590e638b4d4da4f078353bce7a0f75a0` after Gradle retrieved the pinned Flutter engine Maven artifacts over verified HTTPS. Its SHA-256 is `5215725421e1e82b0a0ad851e88bd37bdd44b018b31e992220f5913b514a082d`.
- The APK verifies with an Android Debug v2 signature. Package `ph.ugfitness.monitor` version `1.0.0` targets API 36, supports API 24 and later, and contains ARM64, ARMv7 and x86-64 libraries. Its manifest requests Internet and a signature-protected receiver permission, with cleartext traffic and app backup disabled. The scan of all 140 APK entries found no private credential files or markers. [Android build and verification](flutter_monitor/README.md)

## Final QA checkpoint

- Confirmed and corrected a concurrent account-deactivation race, missing request correlation when GitHub dispatch was interrupted, and keyboard-focus loss during dashboard polling.
- 54 Python tests passed with isolated PostgreSQL and mocked operator calls. Six rendered Chromium scenarios passed. Ten Flutter API/widget tests and static analysis passed, including a narrow large-text sign-in scenario.
- Consolidation repeated the 54 Python and six Chromium scenarios on the reviewed QA tree. The runtime diff covers the three QA corrections, and the deployment artifact is built from the exact final review commit. [QA findings](docs/final-qa.md) · [Release rehearsal](docs/release-rehearsal.md)
- The consolidated guide's 11 command blocks passed PowerShell syntax checking. Offline checks verified argument passing, native error handling and the stop on a queued workflow. [Windows PowerShell owner execution guide](docs/windows-owner-execution.md)
- The HTTPS rehearsal served the exact packaged application revision and passed all 26 checks. The benchmark measured 432 loopback requests with zero unexpected errors over two synthetic history volumes. [QA findings](docs/final-qa.md) · [Rehearsal](docs/release-rehearsal.md) · [Benchmarks](docs/performance-benchmarks.md)
- The owner reports installing the verified debug build and seeing the aggregate monitoring view and staff sign-in screen. Physical staff authentication, background/resume and reconnection still require owner evidence.

## Remaining gates

- Run production preflight and authorization, account recovery if needed, remaining physical device checks, credential rotation and academic acceptance in dependency order. [Owner acceptance checklist](docs/owner-acceptance.md)
