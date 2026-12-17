# UG Fitness system reference

UG Fitness derives estimated occupancy from open visits and reports environmental samples from the monitored zone. Staff use the authenticated dashboard for member and visit operations. The floor display and the member view in the Android monitor expose a limited aggregate feed.

## Architecture and network boundaries

```mermaid
flowchart LR
    Staff["Staff browser"] -->|HTTPS, session and CSRF| App
    Kiosk["Entrance floor display"] -->|HTTPS, aggregate feed| App
    Android["Flutter Android monitor"] -->|HTTPS, aggregate feed and optional staff bearer| App
    RFID["RFID-01 ESP32 and MFRC522"] -->|HTTPS, device key| App
    Comfort["COMFORT-01 ESP32 and SHT31"] -->|HTTPS, device key| App
    subgraph Azure
        App["Azure App Service, Flask application"]
        DB[("Azure Database for PostgreSQL, public schema")]
        App -->|PostgreSQL TLS, port 5432| DB
    end
    Owner["Authorized release operator"] -->|workflow_dispatch after release gates| CI["GitHub Actions"]
    CI -->|OIDC and allowlisted source ZIP| App
```

UG Control serves the staff interface and UG Live serves the public floor view from the same Flask application. UG Monitor uses the same aggregate API through its remote response shape. The ESP32 boards use the Azure HTTPS URLs, validate the configured root CA and hostname, and wait for NTP synchronization. The Android transport requires HTTPS and rejects redirects. Verify the actual Azure ingress, database TLS and deployed revision during owner acceptance. [Firmware](../firmware/README.md) · [Application](../app.py) · [Release workflow](../.github/workflows/main_ugfitness-capstone-api.yml)

## Data model

```mermaid
erDiagram
    MEMBER o|--o{ RFID_CREDENTIAL : assigned_permanent_card
    WALKIN o|--o{ RFID_CREDENTIAL : assigned_temporary_card
    MEMBER o|--o{ VISIT : member_visits
    WALKIN o|--o{ VISIT : guest_visits
    RFID_CREDENTIAL o|--o{ VISIT : original_credential
    IOT_NODE o|--o{ RFID_SCAN_EVENT : receives
    IOT_NODE o|--o{ COMFORT_READING : supplies
    VISIT o|--o{ VISIT_CORRECTION : corrected_by
    USER o|--o{ VISIT_CORRECTION : performs
    USER o|--o{ AUDIT_LOG : records
    ALERT {
        bigint id PK
        text message
        boolean acknowledged
    }
    SYSTEM_SETTING {
        varchar key PK
        text value
    }
```

Every visit has exactly one member or walk-in owner. Partial unique indexes permit one open visit per owner, one active permanent card per member and one assigned temporary card per walk-in. A visit retains its original credential reference when staff replace a member card. Alerts and settings have no foreign-key relationships. [Schema DDL](../init_schema.py) · [Additive indexes](../migrations/001_operational_indexes.sql)

| Table | Identifiers and relationships | Other columns and meaning |
| --- | --- | --- |
| `users` | Bigint `id`, unique `username` | `password_hash`, `full_name`, `role` (ADMIN, MANAGEMENT, STAFF), `active`, creation and update times. |
| `members` | Bigint `id`, unique `member_code` | `full_name VARCHAR(150)`, optional `membership_start` and `membership_end` dates, `account_status` (ACTIVE or INACTIVE), `contact_number VARCHAR(30)`, `notes TEXT`, and creation/update times. Effective status uses the Philippine calendar. |
| `walkins` | Bigint `id` | `full_name`, optional `contact_number` and `notes`, creation time. |
| `rfid_credentials` | Bigint `id`, unique `uid`, nullable `member_id` and `assigned_walkin_id` | `card_type` permanent or temporary, `status` ACTIVE, AVAILABLE, ASSIGNED or INACTIVE, creation/update times. The application recognizes canonical colon-separated and legacy compact uppercase UID forms. |
| `iot_nodes` | Bigint `id`, unique `node_code` | `node_type` RFID or COMFORT, location, firmware version, enabled flag, `last_seen_at`, creation/update times. |
| `visits` | Bigint `id`, exactly one owner, optional `credential_id` | `check_in_at`, optional `check_out_at`, OPEN or CLOSED, RFID or MANUAL entry and exit methods, creation time. |
| `rfid_scan_events` | Bigint `id`, optional `node_id` | UID, result code, protected activity message, `scanned_at`. Recent scan time supports duplicate detection and generic floor feedback. |
| `comfort_readings` | Bigint `id`, optional `node_id` | `temperature_c NUMERIC(6,2)`, `humidity_percent NUMERIC(6,2)` with a 0–100 constraint, and `recorded_at`. The ingestion route also enforces the supported −20 to 80 °C range. |
| `visit_corrections` | Bigint `id`, optional `visit_id` and `user_id` | Action, mandatory reason and creation time. Manual checkout commits this record with the visit and audit update. |
| `alerts` | Bigint `id` | Alert type, INFO/WARNING/CRITICAL severity, message, acknowledged flag, creation and acknowledgement times. |
| `audit_logs` | Bigint `id`, optional `user_id` | Action, optional entity type and ID, details, creation time. The entity reference is descriptive. |
| `system_settings` | Text-valued settings keyed by `key` | `value`, description, `updated_at`. Holds crowd bands and supports configured comfort advisory thresholds. |

The DDL stores event timestamps as `timestamptz`. Membership windows use dates and inclusive boundaries. The web dashboard formats operational timestamps in Asia/Manila. The Android node tile formats its last-seen time in the handset's local zone. [Database definitions](../init_schema.py) · [Dashboard clock](../static/dashboard.js) · [Android display](../flutter_monitor/lib/main.dart)

## API reference

Staff reads accept a current signed session or bearer token. Browser mutations with a session require its CSRF token, except sign-in. Higher roles can perform staff actions. All API responses carry `Cache-Control: no-store`. Check HTTP status and the endpoint's returned fields.

| Method and path | Access | Purpose and response |
| --- | --- | --- |
| GET `/` | Public page shell | Staff sign-in and protected dashboard UI. |
| GET `/floor` | Public | Entrance display page. |
| GET `/api/health` | Public | Liveness and deployed revision when a valid marker exists. |
| GET `/api/ready` | Public | Basic database and application-table readiness, with 503 when unavailable. |
| POST `/api/auth/login` | Public, valid account required | Username/password sign-in, session cookie, CSRF value, bearer token and account fields. Invalid credentials return 401. Repeated failures can return 429 with `Retry-After`. |
| POST `/api/auth/logout` | Session CSRF applies | Clears the browser session cookie. |
| GET `/api/auth/me` | Staff | Current live account and session CSRF value for browser sessions. |
| POST `/api/node-heartbeat` | Device | Enabled node code, its provisioned `X-Device-Key` and optional firmware version. Updates last-seen. Ingestion also requires the matching key and registered node type. |
| POST `/api/rfid-scan` | Device | Enabled RFID node and UID. Returns outcome, and visit/member or walk-in information on the applicable authorized device response. |
| POST `/api/comfort-reading` | Device | Enabled comfort node, Celsius and relative humidity. Commits sample and last-seen, returns 201. |
| GET `/api/dashboard/live` | Staff | One snapshot of occupancy, thresholds, open-visit table and 20 recent RFID outcomes. |
| GET `/api/occupancy`, `/api/occupants/current` | Staff | Count and bands, or current occupant records, respectively. |
| GET `/api/activity/recent` | Staff | Protected scan details. `limit` is bounded to 1–100. |
| GET `/api/nodes` | Staff | Node type, location, firmware, enabled state, last-seen and computed status. |
| GET `/api/comfort/latest` | Staff | Latest COMFORT-01 sample with freshness time, or an empty reading. |
| GET `/api/comfort/history` | Staff | Raw samples or observed-bin averages. `hours` 1–168, `limit` 1–1000, optional `bucket_minutes` 1, 5, 15 or 60. |
| GET `/api/floor` | Public | `people`, `crowd`, `celsius`, `humidity`, `sample_label` and generic `feedback`. With `view=remote`, returns `recorded_at` and `sample_age_seconds` in place of entrance feedback. |
| GET `/api/members` | Staff | Member directory with optional literal case-insensitive search and effective-status filter. |
| POST `/api/members`, PUT `/api/members/<id>` | Staff | Create a unique member code, or update allowed fields including membership dates and account status. |
| POST `/api/members/<id>/assign-rfid` | Staff | Assign or replace a permanent card. Replacement requires the member's visit to be closed. |
| GET/POST `/api/rfid/temp-cards` | Staff | List reusable cards or register a unique UID. |
| POST `/api/rfid/temp-cards/<id>/release` | Staff | Cancel an unused assignment using the displayed walk-in ID and a reason. |
| GET/POST `/api/walkins` | Staff | List recent walk-ins or create one and assign an available card in one transaction. |
| POST `/api/visits/<id>/force-checkout` | Staff | Close an open visit with a reason, release its guest card if applicable and record audit. |
| GET `/api/settings/crowd` | Staff | Current low and moderate maxima. |
| PUT `/api/settings/crowd` | Management or Admin | Set ordered, nonnegative integer maxima and audit the update. |
| GET `/api/audit/recent` | Management or Admin | Protected recent audit trail. |
| GET `/api/alerts`, POST `/api/alerts/<id>/ack` | Staff | List unacknowledged warnings or acknowledge one with an audit entry. |

Device writes require `X-Device-Key`. Typical failures distinguish bad input (400), missing authorization (401), forbidden access (403), missing records (404), conflicts (409), oversized input (413) and database unavailability (503). The default monitoring caps and method-specific validation live in the route definitions. [Route implementations](../app.py) · [Smoke contract](../smoke_test.py)

### Authorization matrix

| Operation | Anonymous | Staff | Management or admin | Device credential |
| --- | --- | --- | --- | --- |
| Sign in with a valid active account, open public pages, read aggregate floor data and minimal health/readiness | Available | Available | Available | Available as public operations |
| Read protected dashboard, occupancy, member, walk-in, node, comfort history, alert and crowd settings data | Denied | Allowed | Allowed | Denied without staff credentials |
| Change member records, assign or release cards, register walk-ins, correct visits or acknowledge alerts | Denied | Allowed | Allowed | Denied without staff credentials |
| Set crowd bands or read recent administrative audit entries | Denied | Denied | Allowed | Denied without staff credentials |
| Submit heartbeat, RFID or comfort events | Device key required | Device key required | Device key required | Allowed for the registered enabled node under endpoint rules |

Browser writes use the signed cookie and its CSRF token. Protected API reads can also use a valid staff bearer credential. Administrator password recovery is a separate operator tool with explicit target and account confirmation. [Authorization implementation](../app.py) · [Recovery](../recover_admin.py)

## Member RFID transaction

```mermaid
sequenceDiagram
    participant Tag as Member card
    participant Reader as RFID-01
    participant API as Flask RFID endpoint
    participant DB as PostgreSQL
    Tag->>Reader: Read MFRC522 UID
    Reader->>API: POST scan with UID and node code
    API->>DB: Lock enabled reader, UID and credential
    alt Duplicate or invalid credential
        API->>DB: Record eligible rejection feedback
        API-->>Reader: Ignore or reject
    else Resolved permanent credential
        API->>DB: Read member under compatible lock and check open visit
        alt Open visit
            API->>DB: Close visit and log checkout
        else Eligible member
            API->>DB: Open unique visit and log check-in
        else Membership outside active dates
            API->>DB: Log entry rejection
        end
        DB-->>API: Commit visit and scan outcome together
        API-->>Reader: Return outcome
    end
```

The reader suppresses repeated taps for 3.5 seconds. The server also checks a three-second scan and correction window. A card that is still active can check out an existing visit after its membership expires. Staff can reconcile a missed exit with a reason, including a legacy visit that references a replaced card. [RFID handler and correction](../app.py) · [RFID firmware](../firmware/rfid_node/rfid_node.ino)

### Membership workflow

```mermaid
flowchart LR
    Member["Staff creates a unique member record"] --> Dates["Set inclusive Philippine membership dates"]
    Dates --> Assign["Assign an active permanent credential"]
    Assign --> Gate["Reader resolves credential and open visit"]
    Gate -->|No open visit, eligible| Entry["Open visit"]
    Gate -->|Open visit, active credential| Exit["Close visit"]
    Member --> Renew["Staff renews or deactivates the same record"]
    Renew --> Gate
```

Credential replacement requires a closed visit. Date or account changes affect new entry eligibility. Authorized corrections preserve the original visit and add an audit record. [Membership routes and effective status](../app.py)

## Walk-in card lifecycle

```mermaid
stateDiagram-v2
    [*] --> Available: Register temporary UID
    Available --> AssignedUnused: Create walk-in and assign
    AssignedUnused --> AssignedOpen: Accepted check-in tap
    AssignedUnused --> Available: Release confirmed assignment with reason
    AssignedOpen --> Available: Accepted checkout or manual correction
```

The release form binds the request to the displayed walk-in ID. On checkout the recorded visit remains associated with the original walk-in while the card becomes available for another guest. A conflicting assignment, a stale release or release during an open visit is rejected. [Walk-in and release routes](../app.py)

## Sensor and monitoring data flow

```mermaid
flowchart LR
    Sensor["SHT31"] -->|Celsius and relative humidity| Node["COMFORT-01, nominal 15-second samples"]
    Node -->|Authenticated HTTPS POST| Validate["Validate node and readings"]
    Validate --> Store["Single DB transaction: sample, last-seen and applicable advisories"]
    Store --> Latest["Latest sample endpoints"]
    Store --> History["Staff history and observed-bin averages"]
    Store --> Alerts["Staff alert review and acknowledgement"]
```

High-temperature and high-humidity advisories open at configured settings, with implementation defaults of 28 °C and 70% RH. The ingestion path suppresses duplicate unacknowledged advisories of the same type for that node. RFID-01 sends a heartbeat nominally every 30 seconds. Staff status distinguishes ONLINE, STALE, OFFLINE, UNKNOWN and DISABLED. Default age bounds are 60 and 180 seconds. [Comfort firmware](../firmware/comfort_node/comfort_node.ino) · [Monitoring routes](../app.py)

### RFID heartbeat and recovery

```mermaid
sequenceDiagram
    participant R as RFID-01 network task
    participant W as Saved Wi-Fi and NTP
    participant A as Azure Flask API
    participant D as PostgreSQL
    R->>W: Connect using saved credentials and synchronize UTC clock
    loop Startup and nominal 30-second intervals while ready
        R->>A: Verified HTTPS POST heartbeat with device key and firmware version
        A->>D: Update last-seen for enabled node code
        A-->>R: Accepted or generic diagnostic status
    end
    Note over R: RFID polling runs independently
    opt Wi-Fi interruption
        R->>W: Retry saved profile with bounded backoff
        W-->>R: Link and synchronized time ready
        R->>A: Send an immediate heartbeat
    end
```

Heartbeat updates node freshness without writing a visit. Each queued scan has a short validity window and a single POST attempt. Staff consult the ledger before repeating a presentation with an unconfirmed outcome. COMFORT-01 publishes a nominal sample every 15 seconds while connected and ready. [Reader scheduler](../firmware/rfid_node/rfid_node.ino) · [Shared network code](../firmware/libraries/UGFitnessDevice/src/UGFitnessDevice.cpp)

## Authentication and synchronization

```mermaid
flowchart LR
    SignIn["Active account and password check"] --> Browser["Secure, HttpOnly session cookie"]
    SignIn --> AppToken["Signed Android bearer token held in memory"]
    Browser --> Writes["Check browser CSRF on mutations"]
    Browser --> Identity["Check live role, active flag and password revision"]
    AppToken --> Identity
    Writes --> Identity
    Identity --> Restricted["Authorized dashboard operations or node status"]
    Anonymous["Anonymous visitor"] --> Public["Public aggregate floor feed"]
```

The staff dashboard refreshes transactions every 3 seconds, facility data every 15 seconds and chart history every 60 seconds while monitoring is visible. Each group serializes its requests. A write can invalidate an older response before requesting a replacement. The floor display waits about 2 seconds after each refresh completes and pauses while hidden. It labels retained values when a request fails. [Dashboard polling](../static/dashboard.js) · [Floor polling](../static/floor.js)

UG Monitor separates `MonitorApi` transport and typed `FacilitySnapshot` data from the Material 3 presentation and application lifecycle. It refreshes the remote floor view every 15 seconds by default while in the foreground. Staff monitoring adds the node-status request in parallel with the floor request. Resume triggers a refresh, sign-out clears in-memory staff state, and explicit credential expiry clears protected state. The estimated occupancy and advisory come from the same aggregate endpoint as UG Live, with the remote response shape. [Android transport](../flutter_monitor/lib/monitor_api.dart) · [Android lifecycle](../flutter_monitor/lib/main.dart) · [Design tokens](../flutter_monitor/lib/monitor_theme.dart)

```mermaid
sequenceDiagram
    participant Staff as Staff dashboard
    participant API as Flask API
    participant Phone as Android monitor
    loop Staff monitoring visible
        Staff->>API: Poll live transaction snapshot
        API-->>Staff: Count, occupants, recent RFID and bands
        Note over Staff,API: Device, latest sample, and alerts every 15s; history every 60s
    end
    loop Android foreground
        par Member snapshot
            Phone->>API: GET /api/floor?view=remote
            API-->>Phone: Aggregates and sample age
        and Staff mode only
            Phone->>API: GET /api/nodes with staff bearer
            API-->>Phone: Node status or expired session
        end
    end
```
