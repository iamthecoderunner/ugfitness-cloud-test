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

## Staff sign-in limits and sessions

The first five failed attempts for a submitted username return the existing generic HTTP 401. Further attempts within five minutes of the first failure return HTTP 429 with `Retry-After` in seconds. A blocked request leaves the window unchanged. A successful sign-in below the limit clears the counter. The same rules apply to known, unknown and disabled usernames. Usernames follow the existing case-sensitive sign-in lookup after trimming.

PostgreSQL serializes attempts for the same username across workers. Its counter uses a keyed digest and stores the count and expiry. It receives no submitted password, raw username, bearer token or IP address in that table. Failed sign-ins remove expired counters in bounded batches. Untrusted forwarding headers have no effect.

A known username can still be temporarily throttled by someone else. Rotating across usernames can still consume password-check resources. The limit covers sign-in only. Issued staff credentials continue to use password-bound revisions, current active status and roles. Logout clears the browser session. A copied cookie or bearer token can remain usable until expiry, password change, account deactivation or signing-key rotation. The default expiry is eight hours and there is no per-token revocation list.

## Owner release and recovery gates

Complete independent review first. For any later production execution, use the reviewed full SHA from the delta report, the exact ZIP checksum and the verified rollback source `3343ac275e4261a7c14548ea0715973ae3d5355d`. The existing Windows guide covers the private native tool setup, read-only administrator identification, database checks, approval gates and manual workflow. Use these Patch 06 additions before its deploy step. The existing helper checks migration 001 and does not apply or verify migration 002. [Windows owner execution guide](windows-owner-execution.md)

1. Confirm the rollback ZIP, restore window and intended database, role and schema. With the approved PostgreSQL client credentials, use `PGSSLMODE=verify-full`, the certificate DNS hostname and an approved root source. Read only during preflight. Confirm PostgreSQL 14 or later and an authenticated TLS connection. Check the verified settings from the intended App Service runtime before approval.

   ```sql
   SELECT current_database(), current_schema(),
          current_setting('server_version_num')::integer,
          current_setting('require_secure_transport', true);
   SELECT ssl, version FROM pg_stat_ssl WHERE pid = pg_backend_pid();
   SELECT to_regclass('public.login_failures'), to_regclass('public.ix_login_failures_expiry');
   ```

2. Stop if the target, backups, roles, TLS evidence or catalog differs from the approved state. If either new object already exists, reconcile against the approved prior migration record and exact DDL before continuing. Apply the checked-in migration only after explicit database-write approval. Use the verified connection, an authorized DDL role and the selected schema. The following block uses the existing password file prepared in the Windows guide and bounds lock and statement time.

   ```powershell
   $env:PGSSLMODE = 'verify-full'
   $env:PGOPTIONS = '-c search_path=public -c lock_timeout=5s -c statement_timeout=30s'
   psql -X -w -v ON_ERROR_STOP=1 --single-transaction -f .\migrations\002_login_failures.sql
   if ($LASTEXITCODE -ne 0) { throw 'Migration failed. Stop and verify both catalog objects.' }
   ```

3. Verify the table and index against the DDL. Confirm the application's effective role has `SELECT`, `INSERT`, `UPDATE` and `DELETE` on `public.login_failures`. If the approved migration role created the table for a separate application role, grant only those table privileges through the authorized database change. Check them using the application role in a read-only connection.

   ```sql
   SELECT privilege, has_table_privilege(current_user, 'public.login_failures', privilege)
   FROM unnest(ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE']) AS required(privilege);
   ```

4. Stage the verified TLS and device settings. Under separate deployment approval, use the guarded manual deployment for the exact reviewed revision. After readiness and the revision marker pass, run the existing staff and public smoke checks. Verify per-node authorization on an independently controlled staging setup. Check production device readiness through approved physical observations and advancing last-seen values. Keep the production smoke heartbeat skipped unless separately authorized.
5. Stop on a failed check or an interrupted or uncertain dispatch. Inspect the database objects and the workflow run before trying again. If rollback is approved, use the verified previous ZIP and its guarded workflow procedure, verify readiness and the served revision and reconcile device credentials with the procedure above. Migration 002 adds only its own table and index, so the previous app can run with both retained. If removal is separately approved, revert all candidate workers first, then drop only `public.login_failures` in a controlled transaction. An application rollback alone requires no restore of membership or visit data.

## Independent acceptance

- Reproduce certificate and hostname verification with the actual provider trust chain in the target runtime. A weak mode, wrong hostname or untrusted root must fail readiness.
- Verify authorized reporting from each node, wrong-key rejection, disabled nodes, temporary allowlisting and independent key replacement. Confirm both installed boards finish physical acceptance at their existing reporting cadence.
- Reproduce five generic failures and the shared cooldown across separate application workers. Check expiry, an unrelated successful sign-in, previously issued sessions and the Android and web feedback.
- Confirm migration 002, application role privileges, public privacy, signed-in regressions, and packaged revision and checksums. Confirm the previous release remains available for rollback with a viable physical device credential plan.

## HTTP logs and FTPS

The repository configures manual deployment through the Azure web-app workflow. The source and supplied findings leave HTTP logging and FTPS state unverified. During separate owner review, confirm whether access logging is needed for this deployment. Review a sanitized sample for method, path, status and correlation fields. Exclude request bodies, credentials, cookies and device headers from logs, and verify access controls and retention. If the owner confirms no FTP or FTPS dependents, disable the unused FTP service through the approved configuration review. Keep the existing HTTPS deployment path.
