# UG Fitness owner execution guide for Windows PowerShell

Run each section in order from a private, interactive Windows PowerShell console with the native prompts visible. Complete the read-only gates before authorizing any production change. Use the exact candidate approved in [Draft PR #1](https://github.com/iamthecoderunner/ugfitness-cloud-test/pull/1). Record the candidate SHA, approver, maintenance window, restore timestamp, prior deployment, and later the dispatch title and run ID in the owner's private release record.

The production target is App Service `ugfitness-capstone-api` in resource group `UGFitness-Capstone`, with PostgreSQL on `ugfitness-capstone-db.postgres.database.azure.com`, database `postgres`. Confirm the authorized Azure subscription and database role before connecting. [Release helper and target checks](../cloud_release.py)

## 1. Prepare the workstation and exact checkout

Use Windows PowerShell 5.1 or PowerShell 7 on Windows, Git, a current GitHub CLI with `gh api --slurp`, Azure CLI, Python 3.14 with the `py` launcher, and authorized network access to GitHub, Azure and PostgreSQL. The Python virtual environment supplies psycopg and the pinned application dependencies. For later acceptance, have the verified Android APK, both ESP32 nodes, authorized test cards and the reference thermometer and hygrometer ready.

Use an existing clean checkout of `iamthecoderunner/ugfitness-cloud-test` with `origin` pointing to the official GitHub repository. To start fresh, run `git clone --branch development/defense-readiness https://github.com/iamthecoderunner/ugfitness-cloud-test.git` and enter the checkout. If needed, run `gh auth login --hostname github.com` and `az login` privately and select the authorized accounts and subscription before running this block.

```powershell
$ErrorActionPreference = 'Stop'
function Invoke-UgNative {
    $ugCommand, $ugArguments = $args
    & $ugCommand @ugArguments
    if ($LASTEXITCODE -ne 0) { throw "$ugCommand failed with exit code $LASTEXITCODE. Stop this step." }
}

$Repository = 'iamthecoderunner/ugfitness-cloud-test'
$ReleaseBranch = 'development/defense-readiness'
$Workflow = 'main_ugfitness-capstone-api.yml'
$Baseline = '01b41110b637d0facaaf3a18ab91cb330e4cc4e8'
$RollbackRun = 48658244778

if (Invoke-UgNative git status --porcelain --untracked-files=no) {
    throw 'Use a checkout with clean tracked files.'
}
Invoke-UgNative gh auth status --hostname github.com
Invoke-UgNative az account show --output table
Invoke-UgNative git fetch origin "refs/heads/$ReleaseBranch"
Invoke-UgNative git switch $ReleaseBranch
Invoke-UgNative git merge --ff-only FETCH_HEAD
$Candidate = (Invoke-UgNative git rev-parse HEAD).Trim()
$Pull = ((Invoke-UgNative gh pr view 1 --repo $Repository --json state,baseRefName,headRefName,headRefOid) -join [Environment]::NewLine) | ConvertFrom-Json
if ($Pull.state -notin @('OPEN','MERGED') -or $Pull.baseRefName -cne 'main' -or
    $Pull.headRefName -cne $ReleaseBranch -or $Pull.headRefOid -cne $Candidate) {
    throw 'PR #1 does not identify this exact release candidate and expected target.'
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

For a resumed release, also match the SHA to the original approval record. If PR #1 is already merged, establish the workflow and deployment state in [Interruption recovery](#7-interruption-recovery-and-rollback) before making any further changes.

## 2. Run read-only preflight and identify the administrator

Use the approved database login and a user-restricted libpq password file. The Windows default is `%APPDATA%\postgresql\pgpass.conf`. The block selects the approved file explicitly with `PGPASSFILE`. Its entry must match `ugfitness-capstone-db.postgres.database.azure.com`, port `5432`, database `postgres` and the authorized database user. Prepare the file privately from the approved secret store. Use an approved CA PEM through `PGSSLROOTCERT` if system trust cannot verify the hostname.

```powershell
Remove-Item -Path Env:PGHOSTADDR,Env:PGSERVICE,Env:PGPASSWORD,Env:DBPASSWORD -ErrorAction SilentlyContinue
$env:PGUSER = Read-Host 'Authorized PostgreSQL operator username'
$env:PGPASSFILE = Read-Host 'Path to your approved, user-restricted pgpass file'
if ([string]::IsNullOrWhiteSpace($env:PGUSER) -or -not (Test-Path -LiteralPath $env:PGPASSFILE -PathType Leaf)) {
    throw 'Configure the approved database login and password file first.'
}
& $Python .\cloud_release.py preflight --commit $Candidate --list-admins
if ($LASTEXITCODE -ne 0) { throw 'Read-only preflight failed. Stop before recovery or migration.' }
$Admin = Read-Host 'Exact active administrator username from the private preflight report'
if ([string]::IsNullOrWhiteSpace($Admin)) { throw 'Identify an existing active administrator.' }
```

Record the selected account ID privately. Check PostgreSQL 14 or newer, the selected schema and usable uniqueness indexes, RFID conflicts and pending indexes. Review any inverted dates or unsupported UIDs with the data owner. Match successful GitHub run `48658244778` at `01b4111` to the Azure deployment record and retain an approved rollback artifact. Confirm a pre-migration timestamp within the reported point-in-time restore window and the authorized restore procedure.

Verify App Service uses Python 3.14, trusted database TLS, HTTPS-only ingress and `SCM_DO_BUILD_DURING_DEPLOYMENT=true` for the source ZIP. Verify OIDC deployment access and login ingress controls from the approved environment. Review setting names and policy privately without exporting values.

**Stop** on a failed preflight, an unexpected target or account, a schema or RFID conflict, unavailable restore coverage, or an unresolved rollback reference. Reconcile these conditions before any change.

## 3. Recover an existing administrator if required

Use the confirmed account directly if sign-in works. Otherwise, obtain separate owner approval to reset that account. The helper checks the host, database, port, exact active administrator and current row version. It updates the password and writes the audit record in one transaction.

```powershell
$env:DBHOST = 'ugfitness-capstone-db.postgres.database.azure.com'
$env:DBNAME = 'postgres'
$env:DBPORT = '5432'
$env:DBUSER = $env:PGUSER
& $Python .\recover_admin.py --host $env:DBHOST --database $env:DBNAME --port 5432 --username $Admin
if ($LASTEXITCODE -ne 0) { throw 'Recovery failed. Reconfirm the target and administrator before retrying.' }
```

Match the displayed account ID to the preflight. Type the displayed `RESET` confirmation and enter the new password twice at the private prompts. Store it in the approved secret store and confirm a new sign-in. Prior credentials bound to the old password are revoked. **Stop** if the account changed, the confirmation differs or the new sign-in fails.

## 4. Transition the workflow under separate owner approval

The workflow at the reported baseline automatically runs on a push to `main`. Obtain approval for the maintenance window, workflow transition and exact reviewed PR. Coordinate a pause on concurrent `main` changes or workflow reruns during this transition. Use the GitHub controls below only during that authorized window.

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
if ($CurrentMain -cne $Baseline) { throw 'Main differs from the checked baseline. Reconfirm the transition state.' }
$CurrentHead = (Invoke-UgNative gh pr view 1 --repo $Repository --json headRefOid --jq .headRefOid).Trim()
if ($CurrentHead -cne $Candidate) { throw 'PR #1 changed since approval.' }
Invoke-UgNative gh workflow disable $Workflow --repo $Repository
$WorkflowState = (Invoke-UgNative gh api "repos/$Repository/actions/workflows/$Workflow" --jq .state).Trim()
if ($WorkflowState -cne 'disabled_manually') { throw 'The legacy workflow is still able to run.' }
Assert-UgWorkflowIdle
```

With the legacy workflow disabled, the owner can mark the exact reviewed PR ready and merge it through the approved GitHub review process. Include the workflow change and application as one reviewed tree. **Stop** if a queued run, branch conflict or unexpected PR update appears. If the transition is already partially complete, go to [Interruption recovery](#7-interruption-recovery-and-rollback) and establish its state before using these controls.

After the approved merge, compare the complete tree before enabling the workflow.

```powershell
$CandidateTree = (Invoke-UgNative git rev-parse "${Candidate}^{tree}").Trim()
$MainTree = (Invoke-UgNative gh api "repos/$Repository/commits/main" --jq .commit.tree.sha).Trim()
if ($MainTree -cne $CandidateTree) { throw 'Main does not match the approved candidate tree.' }
Invoke-UgNative git show "${Candidate}:.github/workflows/$Workflow"
```

Confirm the displayed workflow uses `workflow_dispatch`, and both deployment-path jobs are restricted to `main`. Leave the workflow disabled if the tree or trigger differs.

```powershell
Assert-UgWorkflowIdle
Invoke-UgNative gh workflow enable $Workflow --repo $Repository
$WorkflowState = (Invoke-UgNative gh api "repos/$Repository/actions/workflows/$Workflow" --jq .state).Trim()
if ($WorkflowState -cne 'active') { throw 'The reviewed manual workflow is not active.' }
```

## 5. Approve migration, deploy and verify

Use the combined command after confirming the backup timestamp, the approved transition, the exact release tree and the maintenance window.

```powershell
& $Python .\cloud_release.py release --commit $Candidate --admin $Admin
if ($LASTEXITCODE -ne 0) { throw 'Release did not complete. Reconcile any printed request title before another dispatch.' }
```

The helper repeats preflight. If additive indexes are pending, it requests the exact `MIGRATE` phrase. Approve the database write separately before typing it. The helper checks the restore window and verifies the indexes in one bounded transaction. It then requests the separate `DEPLOY` phrase for the reviewed SHA, rechecks the database and tree, and watches the matching manual GitHub Actions run. Record the request title even if dispatch times out.

After a successful workflow, enter the administrator password only at the private smoke prompt. Record the served revision and successful checks for readiness, staff sign-in and logout, protected data, dashboard shape and public privacy. The production helper leaves device heartbeat testing to separately approved device acceptance. If the workflow succeeded and only smoke was interrupted, run just the smoke step.

```powershell
& $Python .\cloud_release.py smoke --commit $Candidate --admin $Admin
if ($LASTEXITCODE -ne 0) { throw 'Post-deployment smoke failed. Hold acceptance and investigate the deployed revision.' }
```

**Stop** on a migration failure or failed post-check, a source mismatch, uncertain dispatch, unhealthy deployment or wrong served revision. Reconcile what already completed before starting a follow-up action.

## 6. Coordinate device rotation and physical acceptance

Treat the reported device-key exposure as an open incident. In a separately approved window, prepare a replacement in the owner's secret store and stage both ESP32 builds privately. Use Arduino tooling with ESP32 board support, WiFiManager, MFRC522, Adafruit SHT31 and Adafruit BusIO. The following PowerShell utility verifies the configured endpoint certificate and prompts for the replacement key. It creates ignored device headers and setup-password files beside the sketches.

```powershell
& .\firmware\Prepare-Readers.ps1
```

If Windows blocks the script under your execution policy, obtain the approved script execution route. Coordinate the authorized Azure key change and provisioning of both boards using the same replacement. Record the expected gap while devices transition. Verify a fresh RFID-01 heartbeat, a fresh COMFORT-01 sample and retired-key denial through the approved incident procedure. **Stop** if either board lacks fresh authenticated data, identity or TLS trust differs, or the retired key is still accepted. [Rotation and incident procedures](security-review.md)

Use authorized test cards and records for physical acceptance. Verify eligible, expired, inactive and unknown card outcomes, repeat-tap handling, paired check-in and checkout and a walk-in card that returns to the pool. Compare settled occupancy across the ledger, staff view, floor and Android. Record synchronized timing, actual sensor/reference comparisons with calibrated instruments, node disconnection and recovery, and phone staff sign-in, automatic refresh, background/resume and reconnection. Use the preserved debug APK only for approved test purposes and follow the owner signing procedure for distribution. **Stop acceptance** on a mismatch, unexpected visit or missing physical evidence. [Owner checklist](owner-acceptance.md) · [Physical recording sheets](technical-evaluation.md) · [Android signing procedure](../flutter_monitor/README.md)

## 7. Interruption recovery and rollback

| State observed | Safe continuation |
| --- | --- |
| Workflow disabled and promotion incomplete | Verify the expected repository, exact PR head, workflow state and queued runs. Resume the transition only after renewed owner confirmation of the current state. Keep the workflow disabled while the trigger or tree is unresolved. |
| Interrupted before dispatch | Run the read-only preflight again. Check whether indexes are pending or already verified. Use the combined release only after confirming that no dispatch was attempted and that the necessary approvals still apply. |
| Dispatch attempted or status unknown | Find the exact correlation title in GitHub Actions. Review the matching run and the Azure deployment record. Wait for the tracked run or investigate a missing or ambiguous run before authorizing any retry. |
| Migration complete and a separately approved deployment has yet to be dispatched | Use the helper's deploy-only action. It requires verified indexes and checks the candidate tree before requesting deployment authorization. |
| Deployment succeeded and smoke remains pending | Use the smoke-only command in Section 5 for the same candidate. |

```powershell
& $Python .\cloud_release.py deploy --commit $Candidate --admin $Admin
if ($LASTEXITCODE -ne 0) { throw 'Reconcile the recorded deployment request before retrying.' }
```

Run that command only for the confirmed deploy-only case in the table. For application rollback, record the current failed revision and approval, match the prior successful run and its artifact against Azure, then use the owner's approved prior artifact or the exact authorized rerun. The previously reported baseline run is `48658244778`. If using that run, verify its current metadata and watch the new attempt.

```powershell
$RunUri = "repos/$Repository/actions/runs/$RollbackRun"
$Prior = ((Invoke-UgNative gh api $RunUri) -join [Environment]::NewLine) | ConvertFrom-Json
if ($Prior.head_sha -cne $Baseline -or $Prior.head_branch -cne 'main' -or
    $Prior.path -cne ".github/workflows/$Workflow" -or $Prior.conclusion -ne 'success') {
    throw 'The selected rollback run does not match the approved baseline.'
}
$PriorAttempt = $Prior.run_attempt
Invoke-UgNative gh run rerun $RollbackRun --repo $Repository
$Run = ((Invoke-UgNative gh api $RunUri) -join [Environment]::NewLine) | ConvertFrom-Json
if ($Run.run_attempt -le $PriorAttempt) { throw 'Wait for the recorded rerun to appear in Actions and confirm its new attempt.' }
Invoke-UgNative gh run watch $RollbackRun --repo $Repository --exit-status
```

Use the rerun block only after approving that exact rollback. Confirm the new deployment record in Azure and verify the earlier version's health, staff access, floor privacy, settled occupancy and both nodes. Older builds may need revision verification through Azure deployment history. Leave the additive indexes in place for application rollback. A PostgreSQL restore needs a separate approved recovery point, isolated rehearsal and decision about data written since that point. Hold acceptance if the rollback attempt or restored service is uncertain.
