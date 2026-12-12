# Final QA and defense preparation

The review starts at `09ef8eb` on `development/defense-readiness`. The proposed corrections are on `review/final-qa`. Application revision `10dbe881e65d14d14fc66c8156a52116c5cf04e9` supplied the measured software and first exact-package rehearsal. The original verified Android debug APK remains tied to `9866ff1`.

## Prioritized defect register

| ID | Severity | Finding and evidence | Disposition |
| --- | --- | --- | --- |
| QA-01 | High | Concurrent account deactivation and a new RFID tap returned 200 `CHECK_IN` before the correction. The database had already made the admitted member inactive by the time the insert could complete. Observed with separate transactions and a synthetic card. | Fixed. Member resolution now waits on the edit's row lock before deciding entry. The same test returned 403 `MEMBER_INACTIVE` and zero open visits. |
| QA-02 | High | A simulated transport interruption during workflow dispatch could leave the operator without the request ID needed to identify an accepted run. | Fixed. The helper flushes the exact request title before dispatch. The mocked interruption test verifies that the title is available for reconciliation. |
| QA-03 | High | The older setup and handover files retained automatic production-push instructions. Local Git history confirms the previous `main` workflow dispatches on pushes, while the reviewed workflow is manual-only. | Replaced stale operator instructions and added transition gates. Owner must reconcile any existing production workflow runs and authorize the reviewed workflow transition. |
| QA-04 | Medium | A live dashboard poll replaced the focused manual checkout button, leaving the keyboard operator without the action. Reproduced in Chromium. | Fixed. The poll restores focus by visit or alert action ID, with a table fallback when the action disappears. The keyboard checkout passed in the rendered browser. |
| QA-05 | High | Earlier materials report an exposed shared device key. The runtime still uses a shared key for the two configured nodes. | Open owner incident gate. Rehearse and separately authorize rotation on both nodes and Azure. [Device rotation](security-review.md) |
| QA-06 | Medium | Login uses password hashing and a generic denial. Source inspection found no application-side login rate limiter, and the actual Azure ingress policy was outside the isolated rehearsal. | Owner verifies matching rate controls and confidential-request log policy during production preflight. |
| QA-07 | Medium | The browser and Android signed credentials are time-bounded and password-bound. Browser/Android sign-out clears affected local state. Existing signed credentials are checked against live account status, role and password revision. | Documented revocation design. Use approved account disablement or recovery for incident revocation. Session changes beyond this contract require a separate design review. |
| QA-08 | Medium | Software recovery was exercised, while firmware source sends online HTTP requests and has no durable queue for interrupted scans. The connected phone screenshots are owner-reported evidence. | Outstanding physical checks include reader rescan decisions, connectivity loss, device time and CA trust, Android staff sign-in, refresh, background/resume and reconnection. |
| QA-09 | Medium | Concurrency increased p95 and database connection counts under a bounded synthetic load. Real Azure CPU, database connection capacity, live TLS and operating latency remain unmeasured. | Recorded the bottlenecks and retained the current architecture. Collect authorized production capacity and physical timing evidence before making scale claims. [Benchmarks](performance-benchmarks.md) |
| QA-10 | Low | At 390 px, node descriptions and timestamps can wrap awkwardly while headings and controls remain reachable. The sign-in and monitoring UI uses a vector Android icon and default release-mode behavior. | Retained the existing visual design. Check launcher appearance and owner-signed installation before distribution. |

## Audit and coverage

- Authentication and recovery checks use active synthetic accounts. They cover role gates, CSRF, invalid credentials, cookie attributes, password-bound revocation, simultaneous recovery changes and rollback of a failed audit write. The actual administrator and ingress controls await owner verification. [Security design](security-review.md) · [Auth tests](../tests/test_auth.py)
- Membership tests cover inclusive Philippine dates, renewal identity, expired entry denial and checkout of an existing visit. Database-backed tests cover duplicate taps, alternate reader UID formats, permanent-card replacement, guest reuse and a manual correction competing with a scan. [Membership tests](../tests/test_membership.py) · [RFID tests](../tests/test_rfid.py)
- Monitoring and privacy checks cover threshold authorization, comfort bins, heartbeat states, acknowledgement, aggregate allowlists and generic floor feedback. Current chart summaries and read failures communicate stale values. Both screens use recorded open visits as the source of occupancy. [Monitoring tests](../tests/test_monitoring.py) · [System reference](system-reference.md)
- Runtime SQL uses parameter binding, endpoints validate input, and database faults return generic messages. Production configuration checks still depend on the authorized App Service runtime and PostgreSQL environment. [Release operator procedure](release-candidate.md)
- Extra coverage added in this review includes partial-migration rollback, a legacy schema type mismatch, invalid restore-window metadata, a lost dispatch acknowledgement, a locked membership change, keyboard polling and a compact large-text Android sign-in form.

## Actual verification

| Verification | Result and provenance |
| --- | --- |
| Python regression | 54 passed against disposable PostgreSQL schemas and mocked release commands. |
| Exact deployment ZIP and HTTPS | 26 passed, zero failed or skipped. The harness ran the ZIP's extracted Flask source and assets, compared packaged bytes to the selected commit, and verified the served revision. |
| Chromium | Six rendered scenarios passed. Tested desktop and 390 px responsive views, form validation, keyboard focus during polling, alert handling, history, stale/recovery states and public privacy. |
| Flutter | Ten API/widget tests passed. Static analysis found no issues. The widget test rendered a 320 px viewport at 1.6× text scaling, scrolled to humidity and checked the staff dialog's required-field feedback. HTTP responses in those widget tests were synthetic. |
| Release guards | The extracted workflow Bash check accepted the exact reviewed tree and rejected four mismatch or invalid-input cases. Azure metadata and workflow invocation scenarios used mocks. |
| Performance | 432 measured loopback requests across 250 and 5,000 seeded rows per history table, with zero unexpected errors. The result table records per-case latency, concurrency and connection measurements. |
| Installed Android observation | Owner reports installation and a view showing connection status, occupancy, advisory, temperature, relative humidity and staff sign-in. This report supplies no physical test timing, sensor comparison or authenticated production result. |

### Presentation assessment

The rendered staff page gives occupancy and advisory priority, puts measurements alongside refresh state, and separates management controls from staff activity. At 390 px the charts stack, the page fits the viewport and table content remains scrollable. The representative CSS text contrast checks measured 12.97:1 for dashboard body text, 6.14:1 for muted card text, 10.97:1 for primary controls, 7.93:1 for warnings, 10.03:1 for floor values and 8.89:1 for floor advisory text. These are selected color-pair checks; a full assistive-technology review remains separate.

The public floor capture showed a synthetic occupancy update, generic entrance feedback and the empty sensor state. It was generated in its own focused run, which observed recovery in 2,025 ms after the simulated interruption ended.

The Flutter headings, units, sample age, status wording and staff sign-in were inspected through widget rendering. The committed icon and package identity remain appropriate for the approved application. The release-mode build and private signing steps are documented for the owner. [Android release preparation](../flutter_monitor/README.md)

## Deliverables and acceptance

- [Production rehearsal and deployment safety](release-rehearsal.md)
- [Measured performance report](performance-benchmarks.md)
- [Provisional traceability and ISO/IEC 25010:2011 mapping](requirements-traceability.md)
- [System diagrams, data dictionary and API reference](system-reference.md)
- [Staff, member and administrator manuals](operations-manual.md)
- [Defense demonstration, contingencies and panel questions](defense-demo.md)
- [Objective protocols and blank evidence records](technical-evaluation.md)
- [Remaining owner actions](owner-acceptance.md)

The software is ready for owner review. Live production acceptance, firmware and sensor measurements, non-debug release signing and approved academic validation remain pending.
