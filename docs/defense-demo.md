# UG Fitness final defense demonstration

Use an owner-approved hosted HTTPS environment and approved demonstration fixtures. Record the revision served by `/api/health`, both firmware versions, Android APK fingerprint and the evidence date before the session. Match any shown Patch 05 render to its candidate revision and label earlier deployed screens and synthetic captures by source. Prepare the exact-package smoke transcript, test results and redacted physical evidence as separate materials. Schedule physical activity on production-connected devices only after owner authorization.

Explain the two objectives first. RFID verifies registered credentials against active membership and records visits. Environmental monitoring reports current comfort observations and device freshness. Staff can see the underlying visit records and handle exceptions. The floor and member app present an aggregate estimate and advisory.

## Demonstration sequence

| Segment | Action | Observation to show |
| --- | --- | --- |
| 1. System and architecture | Introduce membership verification and facility monitoring. Show the network diagram. | The two ESP32 nodes, authenticated staff UI, floor/Android aggregate view, Azure App Service and PostgreSQL transaction storage. |
| 2. Staff sign-in and member record | Sign in to UG Control on the approved environment. Register a synthetic demo member with the current Philippine membership dates. Assign the approved demo card. | Active account, unique member code, card assignment and protected staff record. Use a separate approved fixture to show an expired or unknown outcome. |
| 3. Member arrival and departure | Tap the assigned card. Show the open visit and public estimate. Wait past the cooldown, then tap for checkout. | One open visit appears and then closes. Staff and public displays converge on the settled count. Identify the reader and screen time bases if latency is recorded. |
| 4. Walk-in card reuse | Register or select an available temporary card. Create a walk-in, assign, check in and check out. Assign the returned card to a second approved fixture. | Availability → assignment → open visit → availability. The prior visit retains its original walk-in. |
| 5. Environment and device continuity | Show COMFORT-01’s current sample, units and sample age and RFID-01's last-seen changing during idle operation. Open an observed time range and its data table. Review an approved isolated alert. | Source node, intervals and gaps are visible. The stored sample can be compared with an instrument reading during a separate calibrated trial. |
| 6. UG Live and UG Monitor | Compare the member app's steady aggregate with the floor. Show refresh and authenticated node status when the physical checks are complete, or use the labeled Flutter rendering. Show anonymous response boundaries and the test evidence. | Counts and units agree at a settled state. The public view exposes aggregates. Owner-approved signing is required for distribution. |
| 7. Evaluation and limitations | Show the traceability matrix, integrated test report, bounded benchmark and objective procedure. Identify pending physical and academic evidence. | Panel can trace each claim to its evidence and reproduce the isolated checks. |

Reset only approved fixtures after the demonstration. Record expected state, actual state, time, equipment and any exception. [Architecture](system-reference.md) · [Traceability](requirements-traceability.md) · [Evidence sheets](technical-evaluation.md)

## Hosted contingencies

| Interruption | Demonstration response |
| --- | --- |
| Azure service unavailable | Confirm the approved health/readiness status and record the outage. Present the diagram and prepared timestamped hosted recordings and exact-package rehearsal evidence. Resume live operations after authorized recovery. |
| Internet unavailable | Explain the connection state, show labeled prior evidence and restore the approved network. Check the first fresh client response and ledger before repeating a scan. |
| ESP32 disconnects | Show last-seen and stale/offline transitions. Check power and authorized Wi-Fi and certificate configuration. Resume on a fresh sample or heartbeat. |
| RFID read fails | Inspect tag placement, reader status, supported UID and cooldown. Check the existing visit before retry. Show the approved exception flow or recorded physical evidence. |
| Staff credentials unavailable | Use the approved backup staff account. Escalate to the owner for exact-account recovery through the audited utility. Keep account material off the projected screen. |
| Android cannot connect | Inspect network, HTTPS endpoint, sample age and app foreground state. Use the floor display for the current aggregate and show the recorded Android example with its evidence label. |
| Dashboard responds slowly | Record endpoint, time and request scope. Use the latest clearly labeled snapshot or prepared evidence while the operator inspects database connection and application readiness. |

## Likely panel questions

| Question | Suggested answer |
| --- | --- |
| How is occupancy computed? | The API counts OPEN visits. The staff live response obtains the rows and count in one read-only database snapshot. The estimate depends on recorded entries, exits and corrections. |
| Does RFID prove who is holding the card? | The reader recognizes a supported tag UID and the backend matches it to a registered credential. Identity depends on correct issuance and controlled use. UID-only cards offer limited resistance to copying or sharing, so staff resolve exceptions. |
| What protects two simultaneous scans? | The endpoint locks the reader, a transaction-scoped UID advisory lock and matching credential rows. Partial unique indexes enforce one open visit per owner. A recent scan or manual checkout can suppress a repeat. |
| What happens when a member expires during a visit? | Inclusive Philippine dates control entry. An active assigned credential can close an existing open visit. A concurrent staff account edit is resolved before a new member entry is accepted. |
| How do you avoid assigning a temporary card twice? | The walk-in creation and card assignment share a transaction and the card row is locked. Checkout returns the card to the pool. Release requires the displayed walk-in ID so an old dialog cannot release a newer assignment. |
| Who can adjust crowd bands or correct visits? | Staff can record a justified manual checkout and audit trail. Management and administrators can adjust the crowd bands and view audit records. |
| How do staff and public traffic differ? | The web uses a secure session and CSRF for writes. Android holds a bearer only for staff node status. The public floor API has an explicit aggregate contract, and the remote Android view omits entrance feedback. |
| What does a live-looking display say about sensor accuracy? | The app can display freshness and node connectivity. Accuracy requires paired measurements against calibrated equipment and documented conditions. |
| What happens if internet drops during a tap? | The reader reports an unconfirmed outcome when a call fails and sends a fresh heartbeat after recovery. Staff check the ledger before an intentional new tap because entry and exit use the same card. The displays identify retained data during an interruption. |
| Why show gaps and use advisory bands? | A history point summarizes only observations within its interval. An empty interval leaves a visible gap. The advisory uses management-configured ranges over the estimated number of open visits. Formal capacity and safety decisions require their own evidence. |
| Why is the backend hosted on Azure? | App Service provides the HTTPS application entry point and PostgreSQL holds the transactional visit and sensor record. The manual deployment workflow checks the reviewed tree before packaging. Hosted uptime and latency require production observations, and the app uses longer-lived records rather than client snapshots for reconciliation. |
| How do you recover a forgotten administrator password? | An authorized operator identifies the exact active administrator, verifies the target database and confirms the action privately. The recovery transaction writes the password change and audit together and invalidates the account's old password-bound credentials. |
| How is deployment controlled? | Preflight verifies candidate, database and backup metadata. Migration and deployment have separate typed confirmations. The workflow independently checks the reviewed tree and exact SHA before packaging. The QA evidence includes isolated execution and mocked operator checks. |
| What did the performance test actually measure? | It measured isolated software with two synthetic history volumes, loopback traffic and bounded concurrent clients. The report lists p50, p95, errors and connections. Physical tap, Wi-Fi and Azure operational timings require their own trials. |
| Can the UG Monitor APK be distributed? | The supplied ARM64 package uses Android Debug signing for owner review. Owner-approved release signing, installation and the target device matrix are distribution gates. |
| How does ISO/IEC 25010:2011 fit your defense? | It organizes the eight quality dimensions used by the adviser. The matrix links each claim to implementation and evidence. Formal manuscript and questionnaire cross-validation require the approved documents and actual study results. |

Physical recognition, environmental error, complete phone authentication, real network recovery, live release acceptance and respondent ratings require owner or academic evidence before they can be stated as completed findings. The key limitations are credential sharing, estimates dependent on recorded exits, sensor placement and calibration, network availability, and bounded evidence from a single isolated runtime. Future separately scoped improvements could cover per-device credentials, approved retention and operational monitoring, and a broader device and accessibility matrix. [Integrated evidence](release-candidate.md) · [Security review](security-review.md)
