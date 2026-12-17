# Patch 06 security hardening

## Application database trust

Set `SSLMODE=verify-full` and use the PostgreSQL server's certificate DNS name as `DBHOST`. Preserve the approved database, role and password settings. `DBPORT` can select an explicit port. The runtime also rejects weaker values of `SSLMODE` and Unix socket or multiple-host configurations. Missing settings and rejected connections leave readiness at HTTP 503.

Set `PGSSLROOTCERT=system` to use the operating system roots through the pinned psycopg binary's libpq. This is the default and requires no additional certificate file in the ZIP. The isolated test used libpq 18 with a fixture root supplied through its OpenSSL system trust configuration. The owner must verify the actual server chain against the App Service runtime's trust store before production approval.

An explicit absolute path to a readable CA PEM is supported when the approved trust store is managed separately. Use public roots from the managed database provider. Before the provider rotates roots, install both the current and announced roots in that trust source, verify readiness against the approved hostname from the intended runtime, and retire the old root once the cutover is confirmed. Record the CA fingerprints and validation result in owner-controlled evidence. [Azure PostgreSQL TLS guidance](https://learn.microsoft.com/azure/postgresql/flexible-server/concepts-networking-ssl-tls)

## Device credentials and transition

| App setting | Installed node | Existing operations |
| --- | --- | --- |
| `DEVICE_API_KEY_RFID_01` | `RFID-01` | Heartbeat and RFID scan |
| `DEVICE_API_KEY_COMFORT_01` | `COMFORT-01` | Heartbeat and comfort reading |
| `DEVICE_LEGACY_NODES` | Named, untransitioned nodes only | Temporary eligibility for the previous `DEVICE_API_KEY` |

The header remains `X-Device-Key`. The server matches that key to the submitted `node_code` before accessing the database. Existing registered node types and enabled flags still govern each operation. Unconfigured identities and mismatched keys receive HTTP 401. A registered, disabled device remains blocked by the endpoint's existing status contract.

Generate distinct independent keys in the owner's secret store. A generated 32-byte value encoded as 64 hex characters fits the backend and the existing firmware header. The backend accepts 32 to 256 visible ASCII characters and denies ambiguous keys. An empty independent setting blocks that node's credential and prevents shared-key fallback. For additional registered nodes, use their exact uppercase hyphenated identifier with hyphens replaced by underscores in the setting suffix.

After independent review and separate owner approval, schedule one maintenance window with an attendance fallback. Save the approved working firmware sources and rollback configuration in owner-only storage. Prepare separate firmware copies or use each board's ignored `device_private.h` to set its new `DEVICE_API_KEY` constant. Keep the CA and Wi-Fi setup configuration intact. The existing `Prepare-Readers.ps1` shared-key prompt is for the legacy backend. Preserve its private output safeguards and use independent key values for this patch. [Firmware upload and physical checks](../firmware/README.md)

1. If both boards can be coordinated at once, use the independent settings and skip the legacy bridge. If a staged transition is necessary, keep the old credential and set `DEVICE_LEGACY_NODES=RFID-01,COMFORT-01` only while both boards still have legacy firmware credentials. Leave their independent settings absent while they await transition.
2. For each board, remove its identifier from the legacy list while setting its independent key. Let all application workers reload the settings. Upload only that board's matching private build and confirm that accepted reports advance its last-seen time. Confirm that the other board stays active. Expect a reporting gap for the board being changed.
3. Verify that the migrated node rejects the former key and the other node's key. Repeat for the other board. Remove `DEVICE_LEGACY_NODES` and `DEVICE_API_KEY` once both pass. Stop on unexpected status codes, stalled reporting or an incorrect node identity.
4. To revoke or replace a key later, keep that node outside the legacy list. Blank its independent setting for revocation or set a fresh value and update only that node's private firmware. The other credential remains usable.

The older backend recognizes a shared credential. If it must be restored after transition, plan a separate, coordinated rollback of both private firmware configurations to an owner-approved shared credential and matching server setting. Prefer a fresh rollback credential if the old key is suspected exposed. Restoring only the ZIP can leave upgraded boards unable to report. Keep verified TLS and record the resulting status of both nodes before ending the rollback window.
