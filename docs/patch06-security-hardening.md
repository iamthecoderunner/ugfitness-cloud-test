# Patch 06 security hardening

## Application database trust

Set `SSLMODE=verify-full` and use the PostgreSQL server's certificate DNS name as `DBHOST`. Preserve the approved database, role and password settings. `DBPORT` can select an explicit port. The runtime also rejects weaker values of `SSLMODE` and Unix socket or multiple-host configurations. Missing settings and rejected connections leave readiness at HTTP 503.

Set `PGSSLROOTCERT=system` to use the operating system roots through the pinned psycopg binary's libpq. This is the default and requires no additional certificate file in the ZIP. The isolated test used libpq 18 with a fixture root supplied through its OpenSSL system trust configuration. The owner must verify the actual server chain against the App Service runtime's trust store before production approval.

An explicit absolute path to a readable CA PEM is supported when the approved trust store is managed separately. Use public roots from the managed database provider. Before the provider rotates roots, install both the current and announced roots in that trust source, verify readiness against the approved hostname from the intended runtime, and retire the old root once the cutover is confirmed. Record the CA fingerprints and validation result in owner-controlled evidence. [Azure PostgreSQL TLS guidance](https://learn.microsoft.com/azure/postgresql/flexible-server/concepts-networking-ssl-tls)
