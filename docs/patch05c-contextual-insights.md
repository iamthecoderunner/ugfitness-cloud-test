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
- `/api/dashboard/attendance` is an authenticated, read-only aggregate. Its eight `days` entries include member and walk-in check-in counts alongside the existing date, count and completion fields. Staff Dashboard scales completed-day bars to the highest recorded completed-day count and displays the aggregate breakdown, the peak and any ties. The current partial day has its own panel and breakdown. Zero denotes a day with zero recorded check-ins.
- Calling `/api/floor` with `context=1` adds `reporting.reader` and `reporting.sensor` as aggregate booleans. The reader flag requires all enabled card readers to be reporting and at least one enabled reader. The sensor flag uses the existing status of the Environment Sensor that supplies the displayed readings. The flags carry no device identifiers, member information or advisory settings. Legacy requests keep the existing fields, and the remote view continues to omit entrance feedback.
- Android staff requests effective advisory settings with the authenticated `/api/comfort/latest` reading. That response includes the sample age for a recorded measurement. Staff views assess the limits only when the sensor reports online and the sample is fresh. The floor and Android member views use their existing measurements and the aggregate reporting flags. Missing reporting information qualifies the displayed readings and counts as unconfirmed.

## Environmental chart interpretation

- A plotted point represents an average for an interval with recorded samples. Gaps preserve the missing intervals and the first or last interval can be partial. Coverage is the percentage of requested intervals containing at least one recorded sample. Sample totals appear when the API supplies counts. This measures the availability of historical observations in the selected period.
- The range shows the smallest and largest plotted interval averages. The recorded sample mean weights each interval by its sample count. Older responses that lack counts show the mean of observed interval averages.
- The earlier and later halves compare observed readings in the selected time range. Each part displays its contributing interval count. Comparisons require readings in both parts and an untruncated response. These descriptive results depend on the samples available in each part of the window.
- The chart's dashed advisory references use the same thresholds as the live Staff Dashboard. When history cannot refresh, the chart labels references as settings from its last update. The recorded intervals table includes sample counts as a text alternative.
