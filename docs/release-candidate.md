# UG Fitness release candidate and handover

The consolidated candidate is on `development/defense-readiness` in `iamthecoderunner/ugfitness-cloud-test`. The reviewed QA checkpoint is `499c5dc` on `review/final-qa`. The reported production baseline is `01b41110b637d0facaaf3a18ab91cb330e4cc4e8` and the reported rollback workflow run is `48658244778`. [Draft PR #1](https://github.com/iamthecoderunner/ugfitness-cloud-test/pull/1) · [Development checkpoint](../DEVELOPMENT_STATUS.md)

## Independent regression review

| Area | Result |
| --- | --- |
| Authentication and recovery | Recovery locks an exact active administrator row and checks its PostgreSQL row version. A concurrent password change without a timestamp update now cancels the request. Recovery preserves the account and revokes the prior password-bound cookie and bearer credentials. A current role change takes effect on the next request. |
| CSRF and authorization | Cookie-authenticated writes require the session CSRF token. Invalid explicit bearer credentials cannot fall back to the cookie. The regression covers rejected mutations, role downgrades and audit rollback. Browser logout clears its cookie. Copied signed credentials remain subject to expiration, password change and the account's live active flag. |
| Dates and card compatibility | Membership dates use Philippine local time and inclusive endpoints. Reassignment preserves existing visits. The shipped ESP32 header, JSON fields, HTTPS targets and firmware sources are the same as the production baseline; the reader's four-, seven- and ten-byte UID formats were exercised. |
| RFID, walk-ins and occupancy | A release confirmation is bound to its displayed walk-in. An old confirmation cannot release a reassigned card. Manual checkout locks historical and current cards in order and suppresses an immediate tap on a replacement card. Real PostgreSQL tests covered competing scan and correction operations and guest-card reuse. |
| Dashboard and public feeds | Polls serialize by group, old responses are suppressed after mutations, and interrupted displays retain a stale indication. Crowd-band fields follow fresh data when idle and preserve staff edits. The floor and Android feeds expose aggregate allowlists. Android gives a confirmed staff expiration precedence over a concurrent floor failure. |
| Production package and migration | The package contains the exact committed application, templates, static assets, requirements and SHA marker. Preflight compares schema and index definitions, detects RFID conflicts and verifies the configured database and restore window. Synthetic rehearsals cover read-only catalog checks, mismatched indexes, transactional application and safe reapplication. |

## Development evidence

| Verification | Latest result |
| --- | --- |
| Python regression | 49 checks passed using isolated PostgreSQL and mocked operator commands. |
| HTTPS smoke | 26 checks passed against the isolated application, including expected revision, static assets, aggregate privacy, staff sign-out and a synthetic heartbeat. |
| Chromium | Five actual browser scenarios passed. |
| Flutter | Nine unit/widget tests, analysis and Dart debug bundle compilation passed. |
| Android APK | The signed debug APK from `9866ff1` passed signature, package identity, manifest permission and credential checks. The owner reports installation and startup. Device authentication, automatic refresh and reconnection checks remain pending. [APK checksum and candidate revision](../DEVELOPMENT_STATUS.md) |

Use the existing isolated PostgreSQL fixture with `UG_TEST_DATABASE_URL` set to the disposable `ugfitness_test` database on an explicit loopback port. The suites create and drop their schemas. [Technical evaluation methods](technical-evaluation.md)

```sh
.venv/bin/python -m unittest discover -v
.venv/bin/python -m tests.loopback_smoke
node --test tests/dashboard.test.cjs
```

## Production handoff

Use the [Windows PowerShell owner execution guide](windows-owner-execution.md) for the ordered release steps, approvals and stop conditions. The guide covers read-only preflight, secure administrator recovery, the legacy workflow transition, migration and deployment confirmations, production smoke, rotation, physical acceptance and rollback.

The rehearsal used isolated PostgreSQL and an exact deployment ZIP. Match the recorded rollback run against Azure before any authorized rollback. Finish the physical and academic evidence with the owner checklist. [Rehearsal and workflow transition](release-rehearsal.md) · [Owner acceptance checklist](owner-acceptance.md)
