# Patch 05C data sources and advisory rules

The review branch starts at `5ee9873a19ba0cf777c3ee9202e04b82094a198c`. The audit examined the schema, API responses and fixture behavior from that revision. Review captures and regressions use synthetic records in disposable PostgreSQL schemas.

## Rules and audience

| Topic | Verified source and interpretation | Guidance |
| --- | --- | --- |
| Crowd Level | The server applies the management-configured bands to open visits. The displayed count estimates occupancy from recorded visits. | Staff can check the floor and direct arrivals when the recorded band is high. The floor display and Android member view direct people to the front desk for availability. Retained counts carry a reconnect or verification message. |
| Indoor Conditions | The web dashboard compares the fresh Environment Sensor sample with the effective advisory thresholds used during ingest. Reaching the setting qualifies because the ingest rule compares the stored measurement using `>=`. | Staff can check ventilation and verify the next sensor sample. Older readings and retained responses prompt a fresh sample. Floors and member screens keep aggregate readings and advise checking with staff when readings age. |
| Open alerts | Environmental alerts record that the configured setting was reached during ingest. An alert remains open until staff acknowledge it. | Review the latest reading and freshness alongside open alerts. An acknowledgment records review of the alert. |
| Device Status | `/api/nodes` derives `ONLINE`, `STALE`, `OFFLINE`, `UNKNOWN` and `DISABLED` from server policy and last contact. Active counts exclude disabled devices. | Check power and Wi-Fi when reported updates are delayed or missing. Staff see a separate message when the status feed itself is retained. |
| Recorded attendance | Each visit contributes one check-in at `visits.check_in_at`. Member and walk-in visits are grouped by Asia/Manila calendar date. The seven completed dates end at the last local midnight. Today covers midnight through the response time. | Compare the completed-day totals and daily mean. The current partial day is shown separately. Attendance counts describe recorded visits. |

The environmental settings are operational advisories for this monitoring project. Chart lines show the settings at fetch time. The application retains historical samples and alert records.

## Authenticated API additions

- `/api/comfort/latest` and `/api/comfort/history` include `advisory_thresholds` with `temperature_c` and `humidity_percent`. The same lookup serves ingest and display. Missing configuration rows resolve to the prior application defaults. Malformed and non-finite values produce an unavailable advisory for that measurement.
- `/api/comfort/history` includes a `window` with server timestamps `start` and `end` for the half-open measurement interval and a `truncated` flag. Bucketed rows add `sample_count`. Existing query parameters, ordering and measurement fields are preserved. A limited response reports the returned intervals and suppresses coverage and comparison claims that would require omitted rows.
- `/api/dashboard/attendance` is an authenticated, read-only aggregate. It returns `as_of`, `time_zone`, and eight `days` entries with `date`, `check_ins` and `complete`. It groups the bounded visit window in a single query. Staff Dashboard refreshes it every five minutes during monitoring and on manual refresh. On error it labels the last successful aggregate with its timestamp.
- The public floor response and Android remote feed retain their existing fields. Device endpoints, firmware, privacy filtering, authorization and deployment workflows retain their established contracts.

## Environmental chart interpretation

- A plotted point represents an average for an interval with recorded samples. Gaps preserve the missing intervals and the first or last interval can be partial. Coverage counts intervals containing a sample, with sample totals when the API supplies counts.
- The range shows the smallest and largest plotted interval averages. The recorded sample mean weights each interval by its sample count. Older responses that lack counts show the mean of observed interval averages.
- The earlier and later halves compare observed readings in the selected time range. Each part displays its contributing interval count. Comparisons require readings in both parts and an untruncated response. These descriptive results depend on the samples available in each part of the window.
- The chart's dashed advisory references use the same thresholds as the live Staff Dashboard. When history cannot refresh, the chart labels references as settings from its last update. The recorded intervals table includes sample counts as a text alternative.
