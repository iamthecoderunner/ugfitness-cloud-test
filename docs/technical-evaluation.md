# UG Fitness objective technical evaluation

Use these procedures for engineering acceptance and the objective testing portion of Chapter 4. Treat the numerical criteria as proposed project targets and record adviser-approved criteria before collecting results. These recording sheets are blank. The owner's reported communication observations are in the release record. [Integrated evidence](release-candidate.md)

## Set up and record the conditions

- Record the candidate commit, firmware revisions and node types, Android APK SHA-256, test environment ID, date and Philippine time, network, operator and test conditions. Record whether data is synthetic or operational and how each observation was made.
- Prepare the two configured ESP32 nodes, known and unknown RFID tags, a staff workstation, a floor display, an Android phone and a reference thermometer and hygrometer. Record reference models, accuracy specifications and calibration dates. Use authorized test cards and records with an isolated HTTPS endpoint for setup and rehearsals.
- Synchronize clocks used for timing. Record server log, browser, device serial or screen-recording time bases. Record attempts from one observer or align the sources using a time marker. Keep RFID identifiers, member details, credentials and private visit records out of shared evidence.
- Record each planned attempt, including failed reads, missed transmissions and timed-out intervals. Repeat scans of one card more than 3.5 seconds apart except during the duplicate-scan case. Record starting occupancy and restore the isolated fixture between cases.
- Record the reference and observed values in their original units. For a percentage report the numerator and denominator. For elapsed time report the sample size, median, 95th percentile and maximum. For percentile calculations use the sorted sample at rank ⌈0.95 × N⌉. List timeouts alongside latency measurements.

## Test cases

Fill in actual result and evidence entries using the recording sheet below. Safety or health interpretations of crowd and comfort observations require separate evaluation.

| ID and objective | Conditions and equipment | Procedure and measurement | Expected outcome and proposed acceptance |
| --- | --- | --- | --- |
| T01 RFID recognition accuracy | Entrance node, representative supported physical tags, consistent tap distance, 100 planned presentations | Tap the labeled tags in a recorded order. Compare an authorized serial trace or received scan event to the expected tag for each attempt. Record misses and extra events. | At least 95 of 100 planned scans recognized with the expected tag. Zero events for a different tag. Document tag type, distance and reader alignment. |
| T02 Registered-member verification | Active member fixture with a known active card and 20 entry attempts, resetting visit state between attempts | Scan the assigned tag. Record acceptance, expected member reference and resulting visit in the protected staff view. | Every recognized eligible entry maps to the expected member and opens exactly one visit. Record recognition misses under T01 and as incomplete verification attempts. |
| T03 Unknown-card rejection | Five unregistered tags and confirmed baseline occupancy | Present each unknown tag once. Observe the transaction result, visit count and public floor message. | Each recognized scan is rejected as an unknown card. Zero new visits or occupancy changes. Floor response contains generic feedback only. |
| T04 Membership dates and status | Active, future, expired and inactive fixtures, plus a member checked in before expiration | Attempt entries for each state. Repeat the status check across the Philippine date boundary using an isolated test clock or scheduled trial. Attempt checkout after the open member expires. | Start and end dates are inclusive. Future, expired and inactive members cannot enter. The active assigned card can close an existing visit. Staff correction remains available if the credential cannot be used. |
| T05 Check-in, checkout and duplicate recognition | Known active tags, two taps per visit with documented cooldown, repeated rapid input | Run 20 paired visits. Compare endpoint or observed results, check-in/out order and row count. Exercise rapid repeat with two readers in isolated integration if only one physical reader is available. | Each accepted pair opens and closes the same visit. Rapid repeats create no extra transition. Report physical and synthetic outcomes separately. |
| T06 Visit-record accuracy and corrections | Authorized staff session, protected visit and audit records, fixture with a missed checkout | Compare expected person reference, method, and time to the stored visit. Attempt manual checkout without a reason, then with one. Retry the request and inspect the audit. | Accepted records contain the correct reference and ordered timestamps. One successful correction writes one reason and one audit event. Rejected and repeated corrections create no additional changes. |
| T07 Estimated occupancy consistency | Controlled baseline, staff dashboard, floor display, scripted scan ledger | At each settled state after a mix of member and walk-in entries and exits, compare expected open visits, staff count, occupant rows and floor count. | All settled states agree with the visit ledger. Note the lag between independently sampled screens. Estimated occupancy remains dependent on recorded entries and exits. |
| T08 Temporary-card lifecycle | Reusable card and two distinct walk-in fixtures | Register, assign, scan in, scan out and reassign. Attempt a conflicting assignment and a release while checked in. Exercise a manual checkout and an unused-card cancellation with reasons. | Each authorized step changes only the intended state. One assignment at a time and no unintended open visits. Card returns to the pool and history still identifies the correct visits. |
| T09 RFID transaction responsiveness | Physical reader, stable documented network, synchronized timestamps, 30 accepted taps | Measure from observed card detection to the committed API result or a precisely defined earliest server confirmation. Record accepted, timed-out and failed requests. | Proposed 95th percentile at most 2 s on the documented network, with zero unexpected timeouts. Record timestamp precision and instrumentation limits. |
| T10 Dashboard synchronization latency | Foreground staff dashboard and floor display, stable network, same trials as T09 | Record commit or server-confirmed operation time and the first correct visible state on each display. Include manual checkout. Record hidden-tab trials separately. | Proposed 95th percentile at most 5 s on the staff dashboard and 4 s on the floor display. Counts converge without an older response replacing a newer one. |
| T11 Temperature measurement comparison | Co-located node and reference thermometer, stable environments, at least 20 paired samples | Let equipment stabilize per its manuals. Pair samples by timestamp and record node and reference °C. Compute signed differences, mean absolute error and maximum absolute error. | Proposed mean absolute error at most 2.0 °C. Report reference uncertainty, separation, stabilization time and measured range. |
| T12 Humidity measurement comparison | Same conditions as T11, reference hygrometer and paired relative humidity readings | Pair timestamps. Compute signed and absolute relative humidity differences in percentage points. | Proposed mean absolute error at most 5 percentage points. Report reference uncertainty and observed humidity range. |
| T13 IoT transmission reliability | Both nodes online and a 30-minute stable observation window | Record expected transmissions at the configured intervals and count accepted new samples and heartbeats. Record reboots and network interruptions. | Proposed at least 95% of scheduled sends reach the backend per node during the stable window. An interval affected by a reboot remains documented. |
| T14 Heartbeat and node status | Enabled nodes, configured online and stale bounds, visible status panel | Observe normally, disconnect one node long enough to cross each configured threshold, then reconnect and observe recovery. Repeat for both node types. | Observed transitions and last-seen times match the configured bounds within the facility refresh interval. Device identity and privacy remain intact. |
| T15 Authentication and privacy | Anonymous, staff, management and administrator sessions, disabled fixture and invalid device key | Attempt protected reads and writes, correct and invalid login, role-restricted changes, logout and access using old credentials after isolated recovery. Inspect public responses and an Android member session. | Each request follows its expected authorization rule. Confidential data is absent from public responses. Recovery changes only the intended eligible account and revokes existing credentials on the candidate. |
| T16 Connectivity interruption and recovery | Controlled network access for desktop, mobile and IoT node, two-minute outage | Interrupt each client in turn. Observe stale/connection states, restore connectivity, and record time to the first fresh state and any repeated visit transitions. | Stale or unavailable state appears within one relevant poll and timeout. On a stable restored link, the dashboard and Android recover by their next successful refresh; no duplicate visit appears. |
| T17 Android monitoring consistency | Installed candidate APK, foreground Android monitor, synchronized floor display on the same authorized backend | Compare occupancy, advisory, sample values and freshness at 20 settled points with the floor feed. Exercise foreground/background, manual refresh and staff session expiry. | Every settled comparison agrees with the same snapshot and units. Proposed 95th percentile at most 20 s for foreground automatic updates. Member view exposes only aggregate monitoring. Record device model and Android version. |

## Recording sheet

Copy the row for each trial or measurement pair. Keep raw evidence in the authorized evaluation storage. Record the attached artifact reference rather than inserting identifiable material in the capstone draft.

| Test ID | Trial | Environment and evidence type | Time PHT | Expected state or reference | Actual result and unit | Elapsed time or signed error | Pass, fail, or pending | Evidence reference and limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
|  |  |  |  |  |  |  | Pending |  |

At the end of each case record applicable acceptance criterion, number attempted, pass and fail counts, timeouts, confidence limits or instrument uncertainty where applicable, and the assessor's review. Keep partial or skipped cases marked pending with a reason. Record any changes to conditions before repeating the case.

### Run cover sheet

| Field | Actual entry |
| --- | --- |
| Run ID, date and Philippine time | |
| Application commit, deployment run and observed revision | |
| Device and reader aliases, firmware and Android version | |
| Android package SHA-256 and installation evidence reference | |
| Environment, approved endpoint, network and starting occupancy | |
| Operator, observer and authorization reference | |
| Time sources and synchronization method | |
| Equipment model, calibration date, resolution and uncertainty | |
| Evidence storage and redacted artifact references | |
| Actual interruptions, deviations or fixture cleanup | |

### Criterion and evidence records

| Case | Proposed technical criterion or internal reference | Adviser-approved threshold and approval reference | Actual summary, failures and limitations | Reviewer and date |
| --- | --- | --- | --- | --- |
|  |  |  |  |  |

| Trial | Expected event and reference | Observed event and timestamp | Synchronized comparison or time delta | Device, network and evidence reference |
| --- | --- | --- | --- | --- |
|  |  |  |  |  |

| Pair | Sample and reference time PHT | Node °C and reference °C | Node % RH and reference % RH | Signed differences, absolute differences and observations |
| --- | --- | --- | --- | --- |
|  |  |  |  |  |

Record network-off and restored times, stale indicator time, first new settled client value, connection conditions and any duplicate or missed transition in the event record. Record successful and denied staff requests and public field checks with synthetic aliases. Keep this objective record separate from questionnaire responses and participant identity data.

## Evidence classification

| Evidence type | Record |
| --- | --- |
| Isolated integration | Commit, PostgreSQL version, test command and result counts. State where a real database, application or browser ran. |
| Mocked unit or widget testing | Commit, fixture and modeled behavior. Identify substituted HTTP, time or lifecycle inputs. |
| Synthetic fixtures | Label generated members, cards, walk-ins and sensor values as synthetic. Record deletion or database disposal. |
| Physical hardware | Record device IDs or aliases, firmware, calibrated reference specifications where applicable and recorded measurements. |
| Live production verification | Record the authorized operator, scope, deployment run and observations from approved operations. Keep database credentials and record contents private. |
| Respondent evaluation | Maintain a separate questionnaire dataset, approved recruitment and consent records, and analysis. |

### Paired reference measurements

Allow both instruments to stabilize together at the documented location. Record a pair only when source and reference times align to the agreed tolerance. Record missing or rejected pairs separately. Temperature error is ESP32 minus reference in °C. Relative humidity error is ESP32 minus reference in percentage points. For each measure, report usable pairs, mean absolute error, mean signed error and largest absolute error. Record instrument tolerance and compare with the adviser-approved criterion.

| Pair | Time PHT | Reference °C | SHT31 °C | Error °C | Reference % RH | SHT31 % RH | Error pp | Accepted evidence ID or reason excluded |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| | | | | | | | | |

### Recognition, transaction and latency log

Use a test tag alias and a shared time base. Count recognition separately from correct check-in or checkout. Record the last settled open-visit count, then compare it with each view after the next successful poll. Record timeouts in the denominator alongside p50, p95 and maximum of completed attempts. Observe the idle RFID heartbeat, relative humidity and temperature sample cadence before and after an approved network interruption.

| Attempt | Test and tag alias | Presentation time | Accepted API or ledger time | First settled view time | Expected / observed transition | Ledger / staff / floor / phone counts | Outcome or timeout | Evidence ID |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| | | | | | | | | |

### Evidence checklist and defect record

- Save the candidate, build fingerprints and evidence type with each recording.
- Keep time bases, ambient conditions, instrument models, attempt count and approved criteria with the result.
- Preserve failures, exclusions, skipped cases, recovery observations and their reasons.
- Redact member data, full RFID identifiers and credentials before placing any evidence in the review archive.
- Save the original evidence privately and reference only its authorized redacted copy in the defense materials.

| Defect ID | Severity and impact | Candidate / environment | Criterion and repro conditions | Expected and observed | Evidence ID | Remediation / retest / owner |
| --- | --- | --- | --- | --- | --- | --- |
| | | | | | | |

## ISO/IEC 25010:2011 evidence map

| Product quality characteristic | Candidate evidence |
| --- | --- |
| Functional suitability | T02–T08 and T17 for intended verification, entry, exit and monitoring. |
| Performance efficiency | T09 and T10 latency distributions and background polling behavior. |
| Compatibility | HTTPS device, browser and mobile response contracts, with model and version observations from T01, T14 and T17. |
| Usability | Observed operation of staff forms, clear monitoring/alert states and accessibility checks. Collect user ratings separately. |
| Reliability | T05, T07, and T13–T16, including repeat requests, transaction rollback and reconnection. |
| Security | T15, credential recovery controls, secret handling and audit evidence. Review IoT security and privacy with ISO/IEC 27400:2022 as supplementary guidance. |
| Maintainability | Reviewable commits, repeatable regression tests, release documentation and migration rehearsal. |
| Portability | Verified Flutter source, Android build and installation checks, plus isolated environment reproduction. |
