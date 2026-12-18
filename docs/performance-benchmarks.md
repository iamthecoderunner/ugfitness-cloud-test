# Integrated software performance and recovery

The Patch 05 runtime checkpoint `7b9c7d33a8b33f989038d95abd3e6173c6c23df1` ran on the selected Linux Cloud executor with Python 3.14.10 and PostgreSQL 17.12. The harness used threaded Werkzeug HTTP and libpq over loopback, without connection pooling. It seeded two disposable schemas with 250 or 5,000 rows in each of the visit, RFID scan and comfort tables. Each schema also had 28 synthetic members with cards. The 432 measured requests produced zero unexpected outcomes, and each dataset finished with the expected 25 open visits.

Use an isolated PostgreSQL database named `ugfitness_test` on an explicit loopback port and set `UG_TEST_DATABASE_URL` privately. Run from the repository root with the pinned Python environment. The supplementary plan script is included under `reproduce` in the private evidence ZIP.

```sh
python -m tests.benchmark_isolated > benchmark.json
PYTHONPATH=. python /path/to/reproduce/history-plan.py > history-plan.json
```

## API latency

Each value is elapsed client time in milliseconds. The p95 uses the nearest-rank sample. Concurrency is the executor pool size. Results include local transport, application processing and database connection setup.

### 250 rows per history table

| Case | Requests | Clients | Median ms | p95 ms | Peak database connections | Errors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Staff login | 12 | 1 | 241.01 | 351.18 | 1 | 0 |
| Staff login burst | 12 | 4 | 616.50 | 798.07 | 4 | 0 |
| Dashboard live | 36 | 1 | 63.04 | 199.98 | 1 | 0 |
| Dashboard live burst | 64 | 8 | 418.75 | 805.96 | 7 | 0 |
| Public remote floor | 36 | 1 | 32.50 | 59.75 | 1 | 0 |
| Environmental history | 24 | 4 | 187.25 | 346.15 | 4 | 0 |
| RFID distinct cards | 8 | 1 | 65.10 | 118.20 | 1 | 0 |
| RFID same reader burst | 16 | 8 | 309.51 | 707.16 | 8 | 0 |
| RFID repeated-card burst | 8 | 8 | 189.49 | 247.91 | 7 | 0 |

### 5,000 rows per history table

| Case | Requests | Clients | Median ms | p95 ms | Peak database connections | Errors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Staff login | 12 | 1 | 217.51 | 269.59 | 1 | 0 |
| Staff login burst | 12 | 4 | 537.26 | 712.25 | 3 | 0 |
| Dashboard live | 36 | 1 | 90.21 | 142.10 | 1 | 0 |
| Dashboard live burst | 64 | 8 | 493.59 | 710.95 | 7 | 0 |
| Public remote floor | 36 | 1 | 38.68 | 64.15 | 1 | 0 |
| Environmental history | 24 | 4 | 138.79 | 185.05 | 3 | 0 |
| RFID distinct cards | 8 | 1 | 53.97 | 67.86 | 1 | 0 |
| RFID same reader burst | 16 | 8 | 295.70 | 603.34 | 8 | 0 |
| RFID repeated-card burst | 8 | 8 | 337.43 | 424.83 | 8 | 0 |

Each repeated-card burst committed one check-in and ignored seven repeats. Eight concurrent workers reached up to eight active database connections. The largest measured p95 was 805.96 ms for the dashboard burst at the smaller fixture size. The two workload runs share a Cloud executor, so the timing differences are insufficient to isolate a scaling trend.

## Database query plan

The supplementary script extracts the actual parameterized aggregate SELECT from the history route. It analyzes the synthetic tables, warms the query and takes 12 executions with `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` per dataset. The 168-hour query uses 15-minute buckets and a 1,000-row limit.

| Seeded sensor rows | Observed intervals | Planning p50 / p95 ms | Execution p50 / p95 ms | Median shared buffer hits |
| ---: | ---: | ---: | ---: | ---: |
| 250 | 5 | 0.21 / 0.42 | 0.19 / 0.54 | 4 |
| 5,000 | 84 | 0.27 / 0.59 | 5.01 / 6.14 | 43 |

Both measured plans grouped and sorted results from a hash join and sequential scans. The requested window covered the generated sensor history. The larger fixture SQL execution p95 was 6.14 ms. Its endpoint p95 was 185.05 ms under four clients and included the rest of the request path. The measured query plan gives limited evidence for a larger or differently distributed deployment.

## Client and device behavior

- Chromium restored visible staff live updates in 3.515 s and public floor updates in 1.896 s after the respective intercepted route resumed. These are individual recovery observations through polling and rendering. The browser suite also verified that delayed requests stay serial within their groups and focus survives redraw. [Browser harness](../tests/dashboard.test.cjs)

- Flutter widget tests used synthetic responses and a controlled clock. They verified manual refresh, non-overlap, foreground scheduling, paused background polling, stale data and recovery. The application source uses a nominal 15-second interval. Phone and Azure latency depend on the approved physical test run. [Widget tests](../flutter_monitor/test/monitor_widget_test.dart)

- The RFID host fixture used simulated readiness, clock and HTTP. It observed the startup heartbeat, 20 scheduled heartbeats over ten idle minutes, a heartbeat after simulated reconnect and a single send for an ambiguous scan. Physical timing, Wi-Fi recovery, sample loss and sensor accuracy are owner acceptance evidence. [Physical procedures](technical-evaluation.md)

These measurements estimate behavior of the isolated workload only. Earlier QA used a distinct runtime snapshot. [Earlier benchmark](https://github.com/iamthecoderunner/ugfitness-cloud-test/blob/499c5dc32ad9575ab50eb3dbfc54b8d69db28b0a/docs/performance-benchmarks.md)
