# Integrated release rehearsal and rollback

The integrated development rehearsal used the exact package generated from `7b9c7d33a8b33f989038d95abd3e6173c6c23df1`, Python 3.14.10 and PostgreSQL 17.12 over loopback. The final review commit is recorded in the integration draft and package checksum record. [Test results](release-candidate.md)

| Check | Result |
| --- | --- |
| Exact archive | `package_release.py` used the full Git SHA and committed allowlist. The rehearsal compared each archived file with the commit and extracted only those files. The ZIP carries the Flask entry point, requirements, two templates, both JavaScript entry points, their stylesheets, and `release_revision.txt`. |
| Application rehearsal | The unpacked app served all 26 HTTPS smoke checks with a trusted loopback certificate and a disposable PostgreSQL schema. Health returned the exact revision. Checks included staff sign-in and logout, protected reads, public floor privacy and synthetic device heartbeat. |
| Database compatibility | Isolated PostgreSQL catalog tests covered incompatible column types, invalid or mismatched indexes, RFID aliases, read-only checks, repeatable additive indexes and transactional rollback on a staged index conflict. The integrated source carries the existing schema and migrations. `date_bin` requires PostgreSQL 14 or later. |
| Trigger and dispatch guards | The YAML has only `workflow_dispatch`, and both deployment-path jobs require `main`. The actual Bash guard accepted a matching tree and rejected a different tree, a missing commit, an invalid SHA and an invalid request ID. Mocked release tests exercised separate approvals and tracked dispatch by request title. |
| Windows guide | PowerShell 7.7.1 parsed nine command blocks on Linux. Offline tests covered native argument boundaries, nonzero exit handling and paginated detection of a queued workflow. |

## Current production rollback evidence

The owner reports the currently served application is `3343ac275e4261a7c14548ea0715973ae3d5355d`. The GitHub workflow run `48972522411` succeeded on `main` at `6a76bc758f792a66716bb169f9876b05bdd88ff4`. Its manual dispatch title records the packaged revision `3343ac2` and a correlation value. The two commits have identical trees. The release helper validates both pieces of run identity. [Successful manual run](https://github.com/iamthecoderunner/ugfitness-cloud-test/actions/runs/48972522411)

GitHub listed an unexpired `ugfitness-python-app` artifact for that run. The current development workspace received a Forbidden response from the Actions artifact download target. The locally retained `ugfitness-app-3343ac2.zip` passed checksum and archive CRC checks. Rebuilding from the exact prior commit produced the same bytes, including `release_revision.txt`. The prior ZIP and checksum accompany the owner handoff. The owner must correlate the run and served revision in Azure before authorizing a rollback.

```powershell
$PriorRevision = '3343ac275e4261a7c14548ea0715973ae3d5355d'
$PriorZip = Join-Path $PWD 'ugfitness-app-3343ac2.zip'
& .\.venv\Scripts\python.exe .\package_release.py $PriorRevision $PriorZip
if ($LASTEXITCODE -ne 0) { throw 'Baseline reconstruction failed. Verify the source and output path.' }
$Expected = '885bb52b5195efbfe999bf976ccca7970dfa085adb72ffc5dae48cbec315b70e'
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $PriorZip).Hash -ine $Expected) {
    throw 'Rollback ZIP digest differs from the recorded baseline.'
}
```

Run the reconstruction in a clean checkout with the baseline commit available and an unused output path. Hold rollback if the exact prior source, baseline bytes or Azure deployment match is unresolved. The earlier automatic workflow at `01b4111` is historical evidence. [Earlier transition rehearsal](https://github.com/iamthecoderunner/ugfitness-cloud-test/blob/3343ac275e4261a7c14548ea0715973ae3d5355d/docs/release-rehearsal.md)

## Authorized release sequence

1. Verify the authorized Azure subscription, App Service hostname and HTTPS-only state, Python 3.14 runtime, source ZIP build settings, approved PostgreSQL host and version, database TLS, schema and conflicts. Verify point-in-time restore coverage and the prior ZIP. Record app setting names and status privately.
2. Confirm the exact active administrator. Recover it only if separately approved and required. The Patch 05 source introduces no migration. Resolve any pending baseline indexes and approve a database change separately before confirming `MIGRATE`.
3. Approve the exact reviewed tree, maintenance window and integration PR. Check for pending runs and the manual workflow. After separate approval and promotion, match `main` to the reviewed tree before confirming `DEPLOY`.
4. Record the request title and watch its matching run. Verify the served SHA at `/api/health`, readiness, authenticated smoke, public privacy, and settled occupancy and both node signals in the approved owner procedure.
5. If interrupted, reconcile preflight, migration and dispatch state before repeating an action. A successful deployment with pending smoke needs the smoke-only step for the same SHA. Use an approved exact prior ZIP or eligible original-run rerun for application rollback. PostgreSQL recovery is a separate approval and data reconciliation decision.

Use the [Windows PowerShell execution and recovery runbook](windows-owner-execution.md) for the actual owner commands and stop conditions.
