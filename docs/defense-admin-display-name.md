# Defense administrator display name

The web sign-in and Android staff session display `users.full_name` for the account that signed in. The display name is separate from the username, password and role. Use this procedure in an owner-approved maintenance window through a private terminal.

1. Rehearse against a synthetic active administrator. For a later production update, use the owner runbook’s read-only preflight on the published release branch to identify the exact intended username and account ID. Open an authorized `psql` session to the verified database with `sslmode=verify-full`. Confirm that the application uses `public.users` and `public.audit_logs`. [Owner preflight](windows-owner-execution.md)
2. Read the active account in a read-only transaction. Record its ID, exact username, current name and row version privately. Stop unless the owner confirms exactly one intended account.

```sql
\set ON_ERROR_STOP on
\prompt 'Exact active administrator username ' defense_username
BEGIN READ ONLY;
SELECT id, username, full_name, role, active, xmin::text AS row_version
FROM public.users
WHERE username = :'defense_username' AND role = 'ADMIN' AND active;
ROLLBACK;
```

3. Obtain separate approval for the confirmed account and the exact new display name before opening the write transaction. The guarded update changes `full_name` and its update timestamp. The audit entry records the account ID and database login in the same transaction.

```sql
\prompt 'Confirmed administrator ID ' defense_id
\prompt 'Current display name from read-only result ' previous_name
\prompt 'Row version from read-only result ' defense_version
\prompt 'Approved new display name ' approved_name
BEGIN;
SET LOCAL lock_timeout = '5s';
WITH renamed AS (
    UPDATE public.users
    SET full_name = btrim(:'approved_name'), updated_at = clock_timestamp()
    WHERE id = :'defense_id'::bigint
      AND username = :'defense_username'
      AND role = 'ADMIN' AND active
      AND xmin::text = :'defense_version'
      AND full_name = :'previous_name'
      AND char_length(btrim(:'approved_name')) BETWEEN 1 AND 150
      AND full_name <> btrim(:'approved_name')
    RETURNING id
)
INSERT INTO public.audit_logs (action, entity_type, entity_id, details)
SELECT 'ADMIN_DISPLAY_NAME_UPDATE', 'user', id, 'Database login: ' || session_user
FROM renamed
RETURNING entity_id;

SELECT id, username, full_name, role, active
FROM public.users WHERE id = :'defense_id'::bigint;
```

4. Issue `COMMIT;` only after one audit row returns the confirmed ID and the verification query shows the approved name, username and active `ADMIN` role. For any mismatch, missing row, timeout or uncertainty, issue `ROLLBACK;` and repeat the read-only identification.
5. Sign out and sign back in on Staff Dashboard and UG Monitor to verify the display name with the existing credentials. To reverse the change, repeat the read-only checks and obtain approval to restore the saved original name with the new row version.
