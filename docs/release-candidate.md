# UG Fitness release candidate and handover

The hardened candidate is on `development/defense-readiness` in `iamthecoderunner/ugfitness-cloud-test`. The separate `review/final-qa` branch contains the final QA fixes and evidence for owner review. The reported production baseline is `01b41110b637d0facaaf3a18ab91cb330e4cc4e8` and the reported rollback workflow run is `48658244778`. [Draft PR #1](https://github.com/iamthecoderunner/ugfitness-cloud-test/pull/1) · [Development checkpoint](../DEVELOPMENT_STATUS.md)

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

## Production operator procedure

Use a private authorized terminal with Python 3.14 and the project dependencies, Azure CLI, Git, GitHub CLI and network access to the named Azure PostgreSQL server. Configure the operator's `PGUSER` and approved libpq authentication privately. An operator-managed `PGPASSFILE` can serve both the release helper and recovery utility. Clear `PGHOSTADDR` and `PGSERVICE` so the helper verifies the intended hostname. The helper uses TLS hostname verification and accepts an approved CA path through `PGSSLROOTCERT`.

1. Check out the exact reviewed development commit with clean tracked files. Run the read-only preflight. Use `--admin "$UG_ADMIN_USERNAME"` when the exact account is known, or use `--list-admins` privately to identify its exact username and ID.

   ```sh
   candidate_sha=$(git rev-parse HEAD)
   python cloud_release.py preflight --commit "$candidate_sha" --list-admins
   ```

   Verify the reported restore window and rollback workflow reference against Azure deployment records. Record a pre-migration recovery timestamp and confirm that the service can restore to it. The catalog check verifies PostgreSQL 14 or newer, application columns, open-visit uniqueness and the exact proposed indexes. Resolve active RFID assignment conflicts before approving a migration. Review inverted membership dates and unsupported UID counts with the data owner. Preserve existing identity and visit records.

2. If the identified administrator cannot sign in, obtain separate recovery authorization. Supply the database identity and use the displayed target and account ID in the confirmation phrase. Enter a new password twice in the private terminal. The utility changes only an existing active administrator and writes its audit entry in the same transaction.

   ```sh
   env -u DBPASSWORD DBUSER="$PGUSER" DBHOST=ugfitness-capstone-db.postgres.database.azure.com DBNAME=postgres \
     python recover_admin.py --host ugfitness-capstone-db.postgres.database.azure.com \
     --database postgres --username "$UG_ADMIN_USERNAME"
   ```

3. Verify the App Service Python 3.14 runtime, trusted database TLS and `SCM_DO_BUILD_DURING_DEPLOYMENT=true` for the source ZIP. Confirm application authorization and login throttling using the approved Azure access. Review the draft and have the owner approve the maintenance window, promotion of the exact reviewed tree and transition from the old `main` push trigger. Check for any in-flight legacy runs and verify the workflow now on `main` before dispatch. The release helper checks the designated candidate branch and the workflow independently verifies that `main` matches the requested tree. [Transition safety](release-rehearsal.md)

4. Use one command for the guarded release. The helper obtains a fresh preflight, asks for the exact database migration phrase when indexes are pending, bounds the lock and statement times and verifies the result in one transaction. The separate deployment phrase authorizes an exact SHA dispatch. The helper watches its request-specific workflow run and performs the HTTPS smoke with private, stateless staff authentication.

   ```sh
   python cloud_release.py release --commit "$candidate_sha" --admin "$UG_ADMIN_USERNAME"
   ```

   Staff sign in again after the credential-format change. The smoke validates the served SHA and assets, role boundary, public and remote field allowlists, live occupancy shape and logout. Use approved device observations for live heartbeat verification. For a completed migration or interrupted watch, use the corresponding guarded resume command after checking Actions for the printed request ID.

   The dispatch correlation title is printed before the remote request. Reconcile that exact title and the run outcome before attempting another dispatch. Use smoke-only verification once the original deployment has succeeded.

   ```sh
   python cloud_release.py deploy --commit "$candidate_sha" --admin "$UG_ADMIN_USERNAME"
   python cloud_release.py smoke --commit "$candidate_sha" --admin "$UG_ADMIN_USERNAME"
   ```

## Rollback and acceptance

Record the regression, deployed SHA and workflow run. Under separate owner authorization, use the last approved application artifact or rerun the verified prior production workflow. For the reported `01b4111` baseline, validate the run against Azure records before an authorized rerun of `48658244778`. Keep the additive indexes for application rollback. Treat recovery of production database records as a separate incident action with a verified restore point and an isolated rehearsal.

After rollback, verify the deployment revision in Azure and check health, protected staff access, floor privacy, settled occupancy and both device readings. Coordinate an incident-sensitive credential change before restoring access to a baseline that used earlier credential-validation behavior.

Use the single dependency-ordered checklist for package authorization, physical testing, objective evaluation and device key rotation. [Owner acceptance checklist](owner-acceptance.md)
