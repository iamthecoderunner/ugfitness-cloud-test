# UG Fitness development checkpoint

## Review state

- Branch `development/defense-readiness`. Use `git rev-parse HEAD` for the exact handover commit. The tested backend and regression source is at `1aae00f`, followed by the evaluation and handover documents.
- Last reported verified production commit `01b41110b637d0facaaf3a18ab91cb330e4cc4e8`, deployment run `48658244778`. Earlier rollback reference `7c44cdb3e5b40bdaf43395f683ae8a0ac80acb17`.
- Independent review is available in the draft pull request and handover. [Draft PR #1](https://github.com/iamthecoderunner/ugfitness-cloud-test/pull/1) · [Release candidate and handover](docs/release-candidate.md)

## Work packages

| Package | Checkpoint and result |
| --- | --- |
| WP01 | `de471d9` adds guarded recovery for an exact active administrator and commits the change and audit together. Signed credentials are bound to the stored password. Deployment requires a new staff sign-in. |
| WP02 | `6cccd32` uses inclusive Manila membership dates and supports renewal, account status, search and card assignment. An eligible card can close a visit after membership expiry. |
| WP03 | `c92c8ee` serializes scans across readers and protects temporary-card assignment, checkout, release and visit history. The additive migration protects card uniqueness and improves monitored query access. |
| WP04 | `42b0cab` provides independently refreshed staff panels, stale-data indicators, responsive workflows and time-bucketed comfort charts. |
| WP05 | `1807dff` includes the Android scaffold, staff monitoring with in-memory bearer credentials and a public remote feed that omits entrance feedback. Eight Flutter tests, static analysis and Dart bundle compilation passed. APK packaging remains blocked. |
| WP06 | `8262488` adds CSRF protection, input limits, safe database errors, restrictive response headers and compatibility for stored compact RFID UIDs. [Security and rotation](docs/security-review.md) |
| WP07 | `1aae00f` adds `status: "ok"` to the existing alerts response alongside the `alerts` array and verifies both. Isolated regression coverage includes migration compatibility, authorization and the monitoring and visit flows. |
| WP08 | `ce7936e` documents 17 technical evaluations and recording templates. Numerical targets await adviser review and actual measurement. [Technical evaluation](docs/technical-evaluation.md) |
| WP09 | The handover consolidates review, database compatibility, release verification, recovery, physical acceptance and rollback. [Release candidate and handover](docs/release-candidate.md) |

## Final isolated verification

- 32 Python tests, 17 loopback HTTPS smoke checks, 4 Chromium scenarios and 8 Flutter API/widget tests passed. The final runs had zero failures or skips. Flutter analysis reported no issues, and pip-audit reported no known vulnerabilities for the tested Python dependencies.
- PostgreSQL 17 rehearsal verified transaction rollback, concurrent scans and assignments, and additive migration on existing rows. A duplicate-legacy fixture rejected the migration with both records intact. The synthetic schemas were removed and the temporary test container was stopped.
- Chromium exercised desktop and 390 px rendering, staff entry points, forced checkout, failed request recovery, authentication expiry and the privacy-limited floor display. Hosted preview owner verification was deferred in the task scope.
- Android packaging reached Gradle `:app:checkDebugAarMetadata` after resolving the local compiler and Android Build Tools. The Cloud proxy returned HTTP 403 for the required Flutter debug engine Maven artifacts at `storage.googleapis.com/download.flutter.io`. The Flutter community mirror was also unavailable. [Reproducible Android build](flutter_monitor/README.md)

## Next authorized action

Review the draft. Complete the APK build in an approved Android build environment with access to the Flutter engine artifacts. Confirm production PostgreSQL version, card preflight counts, backups, trusted configuration and the deployment window before authorizing a release. Production login recovery, coordinated device credential rotation, hardware acceptance, Android installation on a physical device and academic acceptance remain pending.

## Administrator recovery

An authorized operator can run the reviewed `recover_admin.py` with installed Python dependencies from a private, trusted terminal with access to the intended PostgreSQL server. Supply the application’s actual `DBHOST`, `DBNAME`, `DBPORT` if nondefault, and authorized `DBUSER` and `DBPASSWORD` through the operator's protected environment. The tool uses TLS hostname verification for remote hosts. Use the trusted PostgreSQL CA bundle via `PGSSLROOTCERT` if required by the operator's environment.

```sh
python recover_admin.py --host HOST --database DATABASE --username EXACT_ADMIN_USERNAME
```

Verify the displayed username and account ID, type the displayed target confirmation and enter the new password twice. Confirm sign-in with the new password, record the recovery in the incident record and close the privileged shell. A missing, disabled or non-administrator account requires independent operator investigation. A live deployment of the older `01b4111` application continues to use its original credential lifetime behavior until the replacement is deployed.
