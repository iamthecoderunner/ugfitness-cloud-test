# UG Fitness Azure release handover

For the defense-readiness branch, use the current release instructions and acceptance evidence. The procedure below records the earlier predeployment branch. [Defense-readiness handover](docs/release-candidate.md)

The release branch is fix/predeployment. Its parent and application rollback reference is 02406e7cf39fe50c95ea902631bb41589960ec1a, also saved as rollback/azure-02406e7. Use git rev-parse HEAD for the release hash. The original Downloads working tree remains available. Production activation and remote push have not been verified.

## Verified before handoff

The web runtime matches the Azure-only package. In-process Flask checks passed for /, /floor, /api/health, protected occupancy, and all three device endpoints (401 without the device header, 400 for a correctly authenticated empty payload). Database dependencies were stubbed in these checks. No local server was started. The device URLs, header and request fields match the provided firmware. Live TCP connections to Azure were denied and the available GitHub session was unauthenticated. Live database state, configuration writes, administrator creation, physical device samples, and the hosted smoke test remain pending.

## Activate from Azure Bash Cloud Shell

1. Download UG-Fitness-Release.zip and upload it to Bash Cloud Shell using Manage files > Upload. Run the following from the uploaded file's directory. Pick a fresh directory if ug-release already exists.

    unzip UG-Fitness-Release.zip -d ug-release
    cd ug-release
    gh auth status || gh auth login --hostname github.com --git-protocol https --web
    gh repo clone iamthecoderunner/ugfitness-cloud-test checkout
    cd checkout
    git fetch ../release.bundle refs/heads/fix/predeployment:refs/heads/fix/predeployment
    git switch fix/predeployment
    python3 -m venv /tmp/ugfitness-release-env
    source /tmp/ugfitness-release-env/bin/activate
    python -m pip install -q -r requirements.txt
    python cloud_release.py

2. Use the Azure subscription containing UGFitness-Capstone and a GitHub account allowed to push main and workflow files. Enter the administrator username and password at the private prompts. Store the password privately. The release helper checks the previous successful Actions revision, PostgreSQL restore window, schema column types for 12 tables, both unique open-visit indexes, crowd settings and enabled nodes. It does not run init_schema.py or seed_data.py. It creates an administrator only when none is active, verifies an existing administrator on retry, generates a signing secret if required, enables secure configuration, then performs a normal fast-forward push. The existing Actions workflow handles production deployment. No resources are provisioned.

3. The helper watches the workflow and checks the staff and member pages, health, database readiness, login, monitoring endpoints, and authenticated device routes without inserting synthetic device activity. If a gate fails, correct the reported condition and rerun the helper from the same checkout. A changed main commit or an unverified previous deployment requires reconciliation before pushing. If GitHub rejects a protected branch update, follow the repository review process for that commit. If the workflow fails, inspect its failed step before retrying; rerunning the helper alone does not restart a failed workflow.

4. Open the printed staff URL and /floor. Scan a real card twice, allowing for the reader cooldown, and observe check-in and checkout. Confirm a new COMFORT-01 sensor timestamp and authenticated RFID-01 heartbeat. Record the workflow run ID and observed timestamps here. The existing device key is retained for continuity. Its earlier reported exposure remains unresolved until the replacement key can be provisioned on both boards and rotated in Azure together.

## Rollback

Before first push the helper checks that GitHub main and the latest successful main deployment workflow point to 02406e7 and that PostgreSQL reports an earlier restore point. If Azure Deployment Center shows a newer manual deployment, stop and capture that deployment before proceeding. For application rollback use the previously successful workflow run at 02406e7: rerun all jobs for that specific run, then verify /api/health and the two devices. This redeploys the earlier code while retaining existing records. The new admin account and additional secure App Service settings persist. Leave database restore as a separate incident decision; this activation does not delete, truncate, seed or recreate tables.
