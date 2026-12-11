# Security and privacy review

The review covers the candidate Flask and PostgreSQL application, staff and public web views, Android client, and existing ESP32 ingestion contract. Findings are from source inspection and isolated tests. The reported device credential exposure and production sign-in problem require authorized operator follow-up.

| Area | Finding and candidate control |
| --- | --- |
| Account recovery | The tool accepts private confirmed input and verifies host, port, database and exact active administrator. It preserves identifiers, role and activation state and commits the password hash and audit entry together. No schema migration is needed for recovery. |
| Sessions and tokens | Cookies are Secure, HttpOnly and SameSite Lax. Signed browser credentials and bearer tokens expire and are checked against the current user and password revision. The first rollout requires staff to sign in again. Logout clears the browser cookie and Android sign-out removes the in-memory token. A copied signed credential may remain usable until expiry, account disablement or password reset. Disabling an account blocks existing credentials while it is disabled. Change its password before reactivating an account whose credentials may be compromised. |
| Authorization | Staff can manage members, visits and alerts. Management and administrators control crowd bands and can view audit records. Device writes require the established device header and a registered, enabled node appropriate to the endpoint. |
| Browser writes and rendering | Cookie-authenticated mutations require a per-session CSRF token. Explicit bearer requests use bearer authorization. The pages enforce same-origin assets, frame denial and a restrictive content policy. Staff data renders as text and JSON responses disable caching. |
| Inputs and database | Database statements use parameter binding, payloads are size-limited, and mutable fields are validated. Database errors give a generic response and log endpoint and SQLSTATE only. RFID cooldown, row locks and partial indexes protect visit and assignment invariants. |
| Public monitoring | The floor feed exposes estimates, comfort measurements and generic short-lived entrance feedback. The remote view omits entrance feedback and supplies sample freshness. Neither response includes member, visit, credential or protected staff identifiers. |
| Configuration and dependencies | The application requires a strong signing key. Runtime packages are pinned to the tested environment. The Python advisory scan reported no known vulnerabilities for those versions. The Android dependency resolution is recorded in its lockfile. Azure configuration, ingress rate limits and deployed dependency versions still need operator verification. |
| Operational records | Staff reads can contain names, contact data, card IDs and transaction details. Restrict operational and audit access to authorized staff. Redact search query strings and sensitive request headers in ingress logs, and apply the approved data retention and incident procedures. |

## Coordinated device credential rotation

The existing single device key authorizes both nodes. Treat the reported exposure as an incident until an authorized operator completes rotation. The firmware retains its current HTTPS certificate validation, endpoints and header.

1. Inventory the physical RFID and comfort nodes, firmware versions and active node codes. Record the current operational baseline with authorized read-only checks.
2. Agree on a coordinated maintenance window. Generate the replacement credential in the operator’s approved secret store. Prepare both firmware configurations privately. Keep Wi-Fi and device secrets out of Git, chat, screenshots and serial output.
3. Rehearse with independent synthetic credentials on an isolated HTTPS backend. Confirm certificate trust, heartbeat, comfort sample and RFID transaction behavior.
4. During the authorized window, set the replacement device credential in Azure and provision both boards with that same key. Expect requests from any board still using the prior credential to fail until that board is updated. Record the outage window.
5. Confirm authenticated heartbeat and expected node status for both boards, a new comfort sample and an authorized controlled RFID visit. Verify rejection of the retired credential through the incident procedure if the owner still has it. Remove retired values from authorized build and provisioning locations and review unusual device activity.
6. If a board fails to reconnect, diagnose configuration, certificate trust and network access using the new key. Keep the credential rotation and application-code rollback as separate operator decisions.
