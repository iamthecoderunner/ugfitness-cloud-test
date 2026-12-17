# UG Fitness owner execution guide for Windows PowerShell

Run each section in order from a private, interactive Windows PowerShell console with the native prompts visible and transcription off. Use the exact reviewed candidate after its separately approved promotion to `release/integrated-defense-candidate`. Complete the read-only gates before authorizing any production change. Record the candidate SHA, approver, maintenance window, restore timestamp, prior deployment, and later the dispatch title and run ID in the owner's private release record. [Integrated release record](release-candidate.md)

The production target is App Service `ugfitness-capstone-api` in resource group `UGFitness-Capstone`, with PostgreSQL on `ugfitness-capstone-db.postgres.database.azure.com`, database `postgres`. Confirm the authorized Azure subscription and database role before connecting. [Release helper and target checks](../cloud_release.py)

## 1. Prepare the workstation and exact checkout

Use Windows PowerShell 5.1 or PowerShell 7 on Windows, Git, a current GitHub CLI with `gh api --slurp`, Azure CLI, Python 3.14 with the `py` launcher, and authorized network access to GitHub, Azure and PostgreSQL. The Python virtual environment supplies psycopg and the pinned application dependencies. For later acceptance, have the verified Android APK, both ESP32 nodes, authorized test cards and the reference thermometer and hygrometer ready.

Use an existing clean checkout of `iamthecoderunner/ugfitness-cloud-test` with `origin` pointing to the official GitHub repository. To start fresh, run `git clone --branch release/integrated-defense-candidate https://github.com/iamthecoderunner/ugfitness-cloud-test.git` and enter the checkout. If needed, run `gh auth login --hostname github.com` and `az.cmd login` privately and select the authorized accounts and subscription before running this block.

```powershell
$ErrorActionPreference = 'Stop'
function Invoke-UgNative {
    $ugCommand, $ugArguments = $args
    & $ugCommand @ugArguments
    if ($LASTEXITCODE -ne 0) { throw "$ugCommand failed with exit code $LASTEXITCODE. Stop this step." }
}

$Repository = 'iamthecoderunner/ugfitness-cloud-test'
$ReleaseBranch = 'release/integrated-defense-candidate'
$Workflow = 'main_ugfitness-capstone-api.yml'
$Baseline = '3343ac275e4261a7c14548ea0715973ae3d5355d'
$BaselineMain = '6a76bc758f792a66716bb169f9876b05bdd88ff4'
$RollbackRun = 48972522411
$Azure = (Get-Command az.cmd -CommandType Application -ErrorAction Stop).Source

if (Invoke-UgNative git status --porcelain --untracked-files=no) {
    throw 'Use a checkout with clean tracked files.'
}
Invoke-UgNative gh auth status --hostname github.com
Invoke-UgNative $Azure account show --output table
Invoke-UgNative git fetch origin "refs/heads/$ReleaseBranch"
Invoke-UgNative git switch $ReleaseBranch
Invoke-UgNative git merge --ff-only FETCH_HEAD
$Candidate = (Invoke-UgNative git rev-parse HEAD).Trim()
$Pull = ((Invoke-UgNative gh pr view $ReleaseBranch --repo $Repository --json state,baseRefName,headRefName,headRefOid) -join [Environment]::NewLine) | ConvertFrom-Json
if ($Pull.state -notin @('OPEN','MERGED') -or $Pull.baseRefName -cne 'main' -or
    $Pull.headRefName -cne $ReleaseBranch -or $Pull.headRefOid -cne $Candidate) {
    throw 'The integration pull request does not identify this exact candidate and expected target.'
}
$Candidate

if (-not (Test-Path -LiteralPath '.\.venv\Scripts\python.exe')) {
    Invoke-UgNative py -3.14 -m venv .venv
}
$Python = (Resolve-Path -LiteralPath '.\.venv\Scripts\python.exe').Path
Invoke-UgNative $Python -c 'import sys; sys.exit(sys.version_info[:2] != (3, 14))'
Invoke-UgNative $Python -m pip install -r requirements.txt
Invoke-UgNative $Python -m pip check
```

**Stop** if the accounts or Azure subscription differ from the approved targets, the branch cannot fast-forward, the SHA differs from the reviewed SHA, or a dependency command fails. Keep this same terminal and checkout for the remaining sections.

For a resumed release, also match the SHA to the original approval record. If the integration pull request is already merged, establish the workflow and deployment state in [Interruption recovery](#7-interruption-recovery-and-rollback) before making any further changes.

## 2. Run read-only preflight and identify the administrator

Use the existing approved private `.env` in place. The helpers read its database fields in memory and use the operator's verified root bundle at `UGFitness-Recovery/certificates/azure-postgresql-roots.pem` for `verify-full`. Keep the `.env` outside tracked files and out of logs, terminal output and release archives.

```powershell
Remove-Item -Path Env:PGHOSTADDR,Env:PGSERVICE,Env:PGPASSWORD,Env:DBPASSWORD -ErrorAction SilentlyContinue
$DatabaseEnv = (Resolve-Path -LiteralPath (Read-Host 'Path to the existing approved private .env')).Path
$RecoveryRoot = (Resolve-Path -LiteralPath (Read-Host 'Path to your UGFitness-Recovery directory')).Path
$env:PGSSLROOTCERT = (Resolve-Path -LiteralPath (Join-Path $RecoveryRoot 'certificates\azure-postgresql-roots.pem')).Path
$OriginalRollbackZip = (Resolve-Path -LiteralPath (Read-Host 'Path to the original deployment ZIP recovered from run 48972522411')).Path
$OriginalRollbackSha = '9ee81bfe6b816fdf582e6730a9cde633e313fd97613ff04dfb3fd8424c558610'
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $OriginalRollbackZip).Hash -ine $OriginalRollbackSha) {
    throw 'The selected ZIP does not match the recorded original deployment artifact.'
}
& $Python .\cloud_release.py preflight --commit $Candidate --database-env $DatabaseEnv --list-admins
if ($LASTEXITCODE -ne 0) { throw 'Read-only preflight failed. Stop before recovery or migration.' }
$Admin = Read-Host 'Exact active administrator username from the private preflight report'
if ([string]::IsNullOrWhiteSpace($Admin)) { throw 'Identify an existing active administrator.' }
```

Record the selected account ID privately. Check PostgreSQL 14 or newer, the selected schema and usable uniqueness indexes, RFID conflicts and pending indexes. Review any inverted dates or unsupported UIDs with the data owner. Match the successful manual run `48972522411`, which packaged `3343ac2`, to the Azure deployment record. Retain the original deployment ZIP and its checksum in the authorized private release record. Confirm a restore timestamp within the reported point-in-time restore window. [Original artifact and isolated rehearsal](release-rehearsal.md)

Verify App Service uses Python 3.14, HTTPS-only ingress and `SCM_DO_BUILD_DURING_DEPLOYMENT=true` for the source ZIP. Verify OIDC deployment access and login ingress controls from the approved environment. Review setting names and policy privately without exporting values.

**Stop** on a failed preflight, an unexpected target or account, a schema or RFID conflict, unavailable restore coverage, or an unresolved rollback reference. Reconcile these conditions before any change.

### Verify TLS from the App Service runtime

The Windows preflight establishes operator trust. Before migration or dispatch for Patch 06A, use the existing authorized SSH access to the production app container and test its own trust path, DNS name and database login. Run in a private terminal. Use the existing application Python environment. Confirm that it is the App Service worker container and uses the application environment's pinned runtime. If SSH access or the application environment is unavailable, stop and record the blocker.

```powershell
Invoke-UgNative $Azure webapp ssh --resource-group 'UGFitness-Capstone' --name 'ugfitness-capstone-api'
```

Run this read-only probe inside that Linux runtime. It selects `verify-full` for this connection and uses the runtime's own `PGSSLROOTCERT` setting or system trust. It reads the existing database login in memory and prints only the TLS result, effective database role and readiness of the current TLS mode setting.

```bash
python - <<'PY'
import os
from pathlib import Path
import sys

import psycopg

try:
    host = os.environ['DBHOST']
    database = os.environ.get('DBNAME', 'postgres')
    port = os.environ.get('DBPORT') or os.environ.get('PGPORT', '5432')
    trust = os.environ.get('PGSSLROOTCERT', 'system')
    if sys.version_info[:2] != (3, 14) or psycopg.__version__ != '3.3.10':
        raise ValueError()
    if (host, database, port) != ('ugfitness-capstone-db.postgres.database.azure.com', 'postgres', '5432'):
        raise ValueError()
    if os.environ.get('PGHOSTADDR') or os.environ.get('PGSERVICE'):
        raise ValueError()
    if trust != 'system' and (not Path(trust).is_absolute() or not Path(trust).is_file()):
        raise ValueError()
    with psycopg.connect(
        host=host, dbname=database, port=port, user=os.environ['DBUSER'],
        password=os.environ['DBPASSWORD'], sslmode='verify-full', sslrootcert=trust,
        gssencmode='disable', connect_timeout=5,
    ) as conn:
        conn.execute('SET TRANSACTION READ ONLY')
        conn.execute("SET LOCAL statement_timeout = '10s'")
        role, schema, tls, protocol = conn.execute(
            'SELECT current_user, current_schema(), ssl, version '
            'FROM pg_stat_ssl WHERE pid=pg_backend_pid()'
        ).fetchone()
        if schema != 'public' or not tls:
            raise ValueError()
    print(f'App Service database TLS verified using {protocol}.')
    print(f'Effective PostgreSQL role {role}')
    print('Current SSLMODE is candidate-compatible:', os.environ.get('SSLMODE', 'verify-full') == 'verify-full')
except (KeyError, ValueError, OSError, psycopg.Error):
    raise SystemExit('Runtime verification failed. Hold release and confirm runtime, target and certificate trust.') from None
PY
```

Record the successful trust result and exact effective role in the private approval record, then exit SSH. Confirm the approved target runtime will use `SSLMODE=verify-full` or its verified default for the candidate. Recheck after any separately approved trust or role change. A passing probe checks the connection it opened. The current application continues to use its configured TLS mode.

```powershell
$AppDbRole = Read-Host 'Exact effective PostgreSQL role verified inside the App Service runtime'
if ([string]::IsNullOrWhiteSpace($AppDbRole)) { throw 'Record the verified App Service database role.' }
```

## 3. Recover an existing administrator if required

Use the confirmed account directly if sign-in works. Otherwise, obtain separate owner approval to reset that account. The helper checks the host, database, port, exact active administrator and current row version. It updates the password and writes the audit record in one transaction.

```powershell
$env:DBHOST = 'ugfitness-capstone-db.postgres.database.azure.com'
$env:DBNAME = 'postgres'
$env:DBPORT = '5432'
& $Python .\recover_admin.py --host $env:DBHOST --database $env:DBNAME --port 5432 --username $Admin --database-env $DatabaseEnv
if ($LASTEXITCODE -ne 0) { throw 'Recovery failed. Reconfirm the target and administrator before retrying.' }
```

Match the displayed account ID to the preflight. Type the displayed `RESET` confirmation and enter the new password twice at the private prompts. Store it in the approved secret store and confirm a new sign-in. Prior credentials bound to the old password are revoked. **Stop** if the account changed, the confirmation differs or the new sign-in fails.

## 4. Check the manual workflow before owner promotion

The baseline workflow requires a manual dispatch, and both deployment jobs require `main`. Obtain approval for the maintenance window and exact reviewed PR. Coordinate a pause on concurrent `main` changes or workflow runs during the release.

```powershell
function Assert-UgWorkflowIdle {
    $runsUri = "repos/$Repository/actions/workflows/$Workflow/runs?per_page=100"
    $pages = (Invoke-UgNative gh api --paginate --slurp $runsUri) -join [Environment]::NewLine
    $active = @($pages | ConvertFrom-Json | ForEach-Object { $_.workflow_runs } |
        Where-Object { $_.status -ne 'completed' })
    if ($active.Count -gt 0) {
        $active | Select-Object id, status, head_branch, html_url | Format-Table
        throw 'Reconcile the pending workflow runs before continuing.'
    }
}

$CurrentMain = (Invoke-UgNative gh api "repos/$Repository/commits/main" --jq .sha).Trim()
if ($CurrentMain -cne $BaselineMain) { throw 'Main differs from the checked baseline. Reconfirm the release state.' }
$CurrentHead = (Invoke-UgNative gh pr view $ReleaseBranch --repo $Repository --json headRefOid --jq .headRefOid).Trim()
if ($CurrentHead -cne $Candidate) { throw 'The integration pull request changed since approval.' }
$WorkflowState = (Invoke-UgNative gh api "repos/$Repository/actions/workflows/$Workflow" --jq .state).Trim()
if ($WorkflowState -cne 'active') { throw 'Investigate the manual workflow state before promotion.' }
Assert-UgWorkflowIdle
Invoke-UgNative git show "${CurrentMain}:.github/workflows/$Workflow"
```

Confirm the displayed workflow uses `workflow_dispatch` and both deployment-path jobs require `main`. The owner can then mark the exact reviewed PR ready and merge it through the approved GitHub review process. **Stop** if a queued run, branch conflict, trigger change or unexpected PR update appears. Use [Interruption recovery](#7-interruption-recovery-and-rollback) if promotion is already partially complete.

After the approved merge, compare the complete tree before dispatch.

```powershell
$CandidateTree = (Invoke-UgNative git rev-parse "${Candidate}^{tree}").Trim()
$MainTree = (Invoke-UgNative gh api "repos/$Repository/commits/main" --jq .commit.tree.sha).Trim()
if ($MainTree -cne $CandidateTree) { throw 'Main does not match the approved candidate tree.' }
Invoke-UgNative git show "${Candidate}:.github/workflows/$Workflow"
Assert-UgWorkflowIdle
```

## 5. Approve migration, deploy and verify

Check migration 002 after validating the runtime role and backup window. The read-only check verifies the approved table, constraints, expiry index and each required table privilege for the App Service role. A failed check blocks release. If migration 002 already passes, proceed to the deployment command. If either object exists in an unexpected state, stop and review the catalog with the database owner.

```powershell
& $Python .\cloud_release.py preflight --commit $Candidate --database-env $DatabaseEnv --app-db-role $AppDbRole
if ($LASTEXITCODE -ne 0) { throw 'Migration 002 or another preflight check failed. Review before proceeding.' }
```

If both migration objects are absent, use the next block only after separate approval for the schema change and the required table grants. The approved `.env` must identify a role authorized to perform that change. The block applies only the approved migration in one transaction and verifies the result before committing.

```powershell
$MigrationApproval = "MIGRATE 002 ugfitness-capstone-db.postgres.database.azure.com/postgres $Candidate"
if ((Read-Host "Type $MigrationApproval to approve migration 002 and the runtime role grants") -cne $MigrationApproval) {
    throw 'Migration authorization did not match.'
}
@'
from pathlib import Path
import sys

import psycopg
from psycopg import sql

from cloud_release import LOGIN_MIGRATION, ROOT, database_connection, requires_login_migration, verify_candidate
from recover_admin import RecoveryError
from release_schema import ReleaseError, check_login_migration

database_env, role, candidate = sys.argv[1:]
try:
    verify_candidate(candidate)
    if not requires_login_migration(candidate) or not role.strip():
        raise ReleaseError('Confirm the approved migration and the App Service database role.')
    with database_connection(read_only=False, database_env=Path(database_env)) as conn, conn.transaction():
        conn.execute("SET LOCAL lock_timeout = '5s'")
        conn.execute("SET LOCAL statement_timeout = '30s'")
        current_role, table, index = conn.execute(
            "SELECT current_user, to_regclass('public.login_failures'), "
            "to_regclass('public.ix_login_failures_expiry')"
        ).fetchone()
        if table is not None or index is not None:
            raise ReleaseError('Migration objects already exist. Reconcile their exact definitions first.')
        conn.execute((ROOT / LOGIN_MIGRATION).read_text(encoding='utf-8'))
        if role != current_role:
            conn.execute(sql.SQL('GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.login_failures TO {}')
                         .format(sql.Identifier(role)))
        check_login_migration(conn, 'public', role)
    print('Migration 002 and App Service role privileges verified.')
except (ReleaseError, RecoveryError) as error:
    raise SystemExit(str(error)) from None
except (OSError, psycopg.Error):
    raise SystemExit('Migration did not complete. Reconcile the catalog and approval record before retrying.') from None
'@ | & $Python - $DatabaseEnv $AppDbRole $Candidate
if ($LASTEXITCODE -ne 0) { throw 'Stop and verify both catalog objects before any further action.' }
```

Repeat the read-only check after a separately approved migration. Use the combined command after confirming the authorized promotion, approved TLS settings, exact release tree and maintenance window. Coordinate a pause on other schema or role changes until dispatch completes.

```powershell
& $Python .\cloud_release.py release --commit $Candidate --admin $Admin --database-env $DatabaseEnv --app-db-role $AppDbRole
if ($LASTEXITCODE -ne 0) { throw 'Release did not complete. Reconcile any printed request title before another dispatch.' }
```

The helper verifies migration 002 in preflight and again after the separate `DEPLOY` confirmation. Use this guarded path for dispatch. The owner migration block above handles migration 002 separately. If migration 001 indexes are pending, the combined helper requests its existing `MIGRATE` phrase and verifies those indexes in one bounded transaction after separate database-write approval. Record the dispatch request title even if dispatch times out.

Patch 05 carries the existing migration script. Treat pending indexes as a baseline discrepancy to resolve before authorizing a database change.

After a successful workflow, enter the administrator password only at the private smoke prompt. Record the served revision and successful checks for readiness, staff sign-in and logout, protected data, dashboard shape and public privacy. The production helper leaves device heartbeat testing to separately approved device acceptance. If the workflow succeeded and only smoke was interrupted, run just the smoke step.

```powershell
& $Python .\cloud_release.py smoke --commit $Candidate --admin $Admin
if ($LASTEXITCODE -ne 0) { throw 'Post-deployment smoke failed. Hold acceptance and investigate the deployed revision.' }
```

**Stop** on a migration failure or failed post-check, a source mismatch, uncertain dispatch, unhealthy deployment or wrong served revision. Reconcile what already completed before starting a follow-up action.

## 6. Verify the installed devices and physical behavior

Use the existing secure firmware configurations and the owner-approved per-node credential transition. Confirm idle heartbeat continuity and current comfort samples. Verify retired-key denial only within the approved incident procedure. **Stop** if either board lacks fresh authenticated data, identity or TLS trust differs, or the retired key is still accepted. [Device credential transition and rollback](patch06-security-hardening.md#device-credentials-and-transition) · [Windows firmware guide](../firmware/README.md)

Use authorized test cards and records for physical acceptance. Verify eligible, expired, inactive and unknown card outcomes, repeat-tap handling, paired check-in and checkout and a walk-in card that returns to the pool. Compare settled occupancy across the ledger, staff view, floor and Android. Record synchronized timing, actual sensor/reference comparisons with calibrated instruments, node disconnection and recovery, and phone staff sign-in, automatic refresh, background/resume and reconnection. Use the preserved debug APK only for approved test purposes and follow the owner signing procedure for distribution. **Stop acceptance** on a mismatch, unexpected visit or missing physical evidence. [Owner checklist](owner-acceptance.md) · [Physical recording sheets](technical-evaluation.md) · [Android signing procedure](../flutter_monitor/README.md)

## 7. Interruption recovery and rollback

| State observed | Safe continuation |
| --- | --- |
| Promotion incomplete or workflow state changed | Verify the expected repository, exact PR head, workflow state and queued runs. Resume after confirming the current state and owner approval. Hold dispatch while the trigger or tree is unresolved. |
| Interrupted before dispatch | Run the read-only preflight again. Reconcile migration 002 and baseline index status. Use the combined release only after confirming the dispatch state and approvals. |
| Dispatch attempted or status unknown | Find the exact correlation title in GitHub Actions. Review the matching run and the Azure deployment record. Wait for the tracked run or investigate a missing or ambiguous run before authorizing any retry. |
| Migration complete and a separately approved deployment has yet to be dispatched | Use the helper's deploy-only action with the verified runtime role. It checks both migrations and the candidate tree before dispatch. |
| Deployment succeeded and smoke remains pending | Use the smoke-only command in Section 5 for the same candidate. |

```powershell
& $Python .\cloud_release.py deploy --commit $Candidate --admin $Admin --database-env $DatabaseEnv --app-db-role $AppDbRole
if ($LASTEXITCODE -ne 0) { throw 'Reconcile the recorded deployment request before retrying.' }
```

Run that command only for the confirmed deploy-only case in the table. For application rollback, record the failed revision and approval, then correlate run `48972522411` and the recovered original ZIP with Azure. Recheck the original ZIP checksum from Section 2. The isolated rehearsal ZIP has its own checksum and provenance. Use the approved original artifact or an eligible, separately approved rerun. Schedule the coordinated credential rollback before restoring the shared-key backend so both boards can recover reporting. [Rollback artifact reconciliation](release-rehearsal.md) · [Device credential rollback](patch06-security-hardening.md#device-credentials-and-transition)

```powershell
$RunUri = "repos/$Repository/actions/runs/$RollbackRun"
$Prior = ((Invoke-UgNative gh api $RunUri) -join [Environment]::NewLine) | ConvertFrom-Json
if ($Prior.head_sha -cne $BaselineMain -or $Prior.head_branch -cne 'main' -or
    $Prior.path -cne ".github/workflows/$Workflow" -or $Prior.conclusion -ne 'success' -or
    $Prior.event -cne 'workflow_dispatch' -or $Prior.display_title -cnotmatch "^UG Fitness $Baseline [0-9a-f]{32}$") {
    throw 'The selected rollback run does not match the approved baseline.'
}
$PriorAttempt = $Prior.run_attempt
Invoke-UgNative gh run rerun $RollbackRun --repo $Repository
$Run = ((Invoke-UgNative gh api $RunUri) -join [Environment]::NewLine) | ConvertFrom-Json
if ($Run.run_attempt -le $PriorAttempt) { throw 'Wait for the recorded rerun to appear in Actions and confirm its new attempt.' }
Invoke-UgNative gh run watch $RollbackRun --repo $Repository --exit-status
```

Use the rerun block only after approving that exact rollback. Confirm the new deployment record in Azure and verify `/api/health` serves `$Baseline`. Run the smoke action for `$Baseline` and verify both node signals and settled occupancy. Retain the additive indexes and migration 002 table during application rollback. A PostgreSQL restore needs a separate approved recovery point, isolated rehearsal and decision about data written since that point. Hold acceptance if the rollback attempt or restored service is uncertain.
