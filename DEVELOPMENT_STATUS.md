# UG Fitness development checkpoint

- Branch `development/defense-readiness`. The current checkpoint is the branch HEAD. Use `git log -1 --oneline` for its exact commit.
- Last verified production baseline `01b41110b637d0facaaf3a18ab91cb330e4cc4e8`, deployment run `48658244778`. Earlier rollback reference `7c44cdb3e5b40bdaf43395f683ae8a0ac80acb17`.
- WP01 implemented interactive, target-confirmed recovery of an exact active administrator. Password change and operator audit are one transaction. Current credentials become invalid when the stored password changes. The first candidate deployment requires browser and staff app users to sign in again.
- WP01 verification passed 9 tests with no failures or skips using an ephemeral PostgreSQL 17 container on loopback and fresh synthetic schemas. The suite covers authentication, expiration, roles, recovery, audit rollback and unrelated-account isolation.
- WP02 uses inclusive Manila-local membership dates. Future memberships are pending. An existing open visit can be closed with the member's active card after expiration or account deactivation. Staff can also correct a visit with a recorded reason.
- WP02 adds staff registration, editing, renewal, status filtering and confirmed RFID replacement. Existing member codes and visits are preserved. An explicitly blank date clears that optional bound. The combined backend suite passed 14 tests with no failures or skips. Dashboard script syntax passed. Rendered workflows will be verified in WP04 and WP07.
- Next authorized action is WP03 visit and temporary-card consistency. WP04 through WP09 remain scheduled.
- Open defect. The authenticated alerts response has an `alerts` list while the smoke check also expects `status: "ok"`.
- Owner-reported onboarding and synthetic validation are prior evidence. Physical hardware acceptance, live login recovery, production operation and hosted preview verification remain pending.

## Administrator recovery

An authorized operator can run the reviewed `recover_admin.py` with installed Python dependencies from a private, trusted terminal with access to the intended PostgreSQL server. Supply the application’s actual `DBHOST`, `DBNAME`, `DBPORT` if nondefault, and authorized `DBUSER` and `DBPASSWORD` through the operator's protected environment. The tool uses TLS hostname verification for remote hosts. Use the trusted PostgreSQL CA bundle via `PGSSLROOTCERT` if required by the operator's environment.

```sh
python recover_admin.py --host HOST --database DATABASE --username EXACT_ADMIN_USERNAME
```

Verify the displayed username and account ID, type the displayed target confirmation and enter the new password twice. Confirm sign-in with the new password, record the recovery in the incident record and close the privileged shell. A missing, disabled or non-administrator account requires independent operator investigation. A live deployment of the older `01b4111` application continues to use its original credential lifetime behavior until the replacement is deployed.
