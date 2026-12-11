# Release rehearsal and transition safety

The rehearsal used exact application revision `10dbe881e65d14d14fc66c8156a52116c5cf04e9`, isolated PostgreSQL 17.12 and disposable synthetic data. The QA branch starts at `09ef8eb`. The operator helper still requires the exact release candidate on `development/defense-readiness` and verifies that the development tree matches `main` before dispatch.

## Rehearsed controls

| Control | Evidence and result |
| --- | --- |
| Read-only preflight | Real catalog checks ran in a read-only transaction against the disposable schema. Mocked connection checks verified the exact intended host, TLS hostname verification and default read-only setting. |
| Compatibility | An incompatible legacy column, a mismatched index and a missing valid open-visit invariant were rejected. The checker verifies PostgreSQL 14 or newer, declared types, required uniqueness, known enabled nodes and valid crowd bands. |
| Restore window | Mocked Azure metadata exercised a ready server and valid window, and rejected a different host, unready state, zero retention, missing timestamp, naive timestamp and a future boundary. Actual recovery coverage remains an owner-side check. |
| Conflict detection and preservation | Real PostgreSQL rejected duplicate member assignments and ambiguous canonical/compact UIDs before index changes. Synthetic scan, card and visit rows survived successful migration and repeat application. |
| Partial migration rollback | A synthetic relation occupied the name of the last index. PostgreSQL created an earlier missing index within the transaction, the final check rejected the incomplete result, and the earlier index and all test rows returned to their original state. Removing the obstruction allowed a clean retry and an idempotent repeat. |
| Exact ZIP | The rehearsal extracted the allowlisted committed files, compared each byte to Git and started Flask from the extracted files. The exact revision marker was served by `/api/health`. All 26 isolated HTTPS checks passed, including auth, asset delivery, aggregate privacy and a synthetic heartbeat. |
| Dispatch gates | A local run of the workflow's Bash check accepted a matching committed tree. It rejected a different tree, invalid SHA syntax, a missing commit and an invalid request ID. Both workflow jobs are guarded to the `main` ref. |
| Authorization and interruption | Mocked operator tests verified separate migration and deployment confirmations, verified no write connection after declining migration, and checked the unique dispatch title. The helper now prints the correlation ID before attempting the remote call. |
| Rollback practice | GitHub reported run `48658244778` as successful, triggered by a push to `main` at `01b4111`, with the expected Azure workflow name. The owner still needs to match that run to the actual Azure deployment record and available rollback artifact. [GitHub run](https://github.com/iamthecoderunner/ugfitness-cloud-test/actions/runs/48658244778) |

Run the isolated checks from the reviewed checkout with the disposable `UG_TEST_DATABASE_URL` configured privately.

```sh
.venv/bin/python -m unittest tests.test_release tests.test_migration -v
.venv/bin/python -m tests.loopback_smoke --commit "$(git rev-parse HEAD)"
```

The checked-in test harness accepts only `ugfitness_test` on an explicit loopback port. Operator and Azure responses were simulated. [Rehearsal harness](../tests/loopback_smoke.py) · [Release regressions](../tests/test_release.py) · [Workflow](../.github/workflows/main_ugfitness-capstone-api.yml)

## Transition from the legacy automatic workflow

Git history at `01b4111` contains a push trigger for `main` and also supports manual dispatch. The reviewed workflow has only manual dispatch, the two `main` guards, exact tree verification and GitHub deployment concurrency.

| Operation | Production effect to consider |
| --- | --- |
| Push or merge an application-only change while the old workflow is on `main` | The legacy workflow can deploy automatically. The transition must account for the workflow definition in the actual `main` revision created by the owner. |
| Rerun a previous successful or failed production workflow | The selected run can redeploy its original code and uses its own workflow revision. Match the exact prior run and artifact against Azure first. |
| Run a manual workflow on `main` | The legacy definition also has manual dispatch. Confirm that the active workflow is the reviewed guarded version before invoking the release helper. |
| Run `cloud_release.py migrate` | After matching authorization, it can write PostgreSQL indexes even if application deployment is not yet authorized. |
| Run `cloud_release.py deploy` or `release` | The matching explicit confirmation can dispatch an Azure deployment. `release` can also request a confirmed migration first. |
| Push the QA review branch | The reviewed workflow has no push event and production jobs require the `main` ref. This publishes review material for the owner. |

For the authorized transition, review any queued or in-progress legacy production runs, coordinate the maintenance window, and approve the workflow transition and the exact candidate tree together. Confirm the resulting `main` workflow trigger and reviewed tree before dispatch. Use a single release command after those prerequisites are recorded. The QA branch is the review location. Any promotion to the documented release candidate branch and eventual production activation require owner approval. [Guarded operator commands](release-candidate.md)

## Resume and rollback

1. **Interrupted before a migration commit.** Rerun the read-only preflight to determine the actual index state. Uncommitted transactional changes roll back when the connection closes. If indexes are pending, investigate the interruption and use the separately confirmed migration. If the migration already committed, the preflight recognizes it.
2. **Interrupted after a dispatch was attempted.** Find the exact `UG Fitness <candidate SHA> <request ID>` title printed before dispatch was attempted. Inspect the matching run and its deployment result. Resolve any uncertain or multiple matches before retrying. Watch that run to completion and use the smoke-only action after an approved successful deployment.
3. **Application rollback.** Record the failed deployed revision and run, confirm the last approved artifact against Azure history, and obtain separate owner authorization before redeploying it. Check revision, health, protected access, floor privacy and the two node signals. Additive indexes remain present during an application rollback.
4. **Database recovery.** Treat an actual restore as its own incident decision. Confirm the restore timestamp and data-loss scope, restore to an authorized isolated target first, and reconcile records before any production recovery. Verify compatibility with the selected application release.

Owner acceptance includes App Service runtime and ZIP build settings, actual access and restore window, any administrator recovery, production smoke, physical test evidence and credential rotation. [Owner checklist](owner-acceptance.md)
