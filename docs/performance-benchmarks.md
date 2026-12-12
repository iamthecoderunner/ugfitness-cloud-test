# Isolated software benchmark

Measured on December 12, 2026 (Philippine time) against application revision `10dbe881e65d14d14fc66c8156a52116c5cf04e9`. The Cloud executor reported AMD EPYC 7763, a two-vCPU cgroup quota, 8 GiB memory limit, Linux x86-64 kernel 6.18.64 and Python 3.14.10. PostgreSQL 17.12 ran in the existing isolated container over an explicitly bound loopback port. Flask used threaded Werkzeug HTTP over loopback, and the benchmark counted real libpq opens. Login used the application's default password hashing.

Each run used one synthetic staff account, 28 members with synthetic card identifiers and both configured node types. Before the first measured request, each of the three history tables contained either 250 or 5,000 rows. Each run used a separate disposable schema and the low-volume sequence ran first. The history request covered 168 hours in 15-minute bins. Request counts exclude seeding, one initial bearer login and final checks. End-to-end times include reading and decoding the response. The p95 uses nearest rank, and expected duplicate ignores count as successes.

```sh
.venv/bin/python -m tests.benchmark_isolated
```

Supply the fixture's isolated `UG_TEST_DATABASE_URL` privately. The test fixture requires the database name `ugfitness_test` and an explicit loopback address and port. [Benchmark implementation](../tests/benchmark_isolated.py) · [Database isolation](../tests/postgres_fixture.py)

## Recorded requests

### 250 seeded rows per history table

216 measured requests over 5.977 seconds of workload time.

| Workload | Requests | Clients | Seconds | Median ms | p95 ms | Error rate | DB opens / peak open |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Staff login | 12 | 1 | 1.486 | 118.35 | 160.79 | 0.00% | 12 / 1 |
| Staff login burst | 12 | 4 | 0.923 | 277.60 | 406.90 | 0.00% | 12 / 4 |
| Dashboard live | 36 | 1 | 1.044 | 26.80 | 39.70 | 0.00% | 72 / 1 |
| Dashboard live burst | 64 | 8 | 1.098 | 135.91 | 177.08 | 0.00% | 128 / 6 |
| Public remote floor | 36 | 1 | 0.587 | 14.63 | 28.98 | 0.00% | 36 / 1 |
| Environmental history | 24 | 4 | 0.359 | 56.14 | 70.78 | 0.00% | 48 / 3 |
| RFID distinct cards | 8 | 1 | 0.163 | 20.14 | 21.73 | 0.00% | 8 / 1 |
| RFID same reader burst | 16 | 8 | 0.234 | 90.92 | 220.94 | 0.00% | 16 / 8 |
| RFID repeated-card burst | 8 | 8 | 0.083 | 63.97 | 73.92 | 0.00% | 8 / 6 |

### 5,000 seeded rows per history table

216 measured requests over 6.085 seconds of workload time.

| Workload | Requests | Clients | Seconds | Median ms | p95 ms | Error rate | DB opens / peak open |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Staff login | 12 | 1 | 1.412 | 118.36 | 138.70 | 0.00% | 12 / 1 |
| Staff login burst | 12 | 4 | 0.942 | 288.11 | 422.79 | 0.00% | 12 / 3 |
| Dashboard live | 36 | 1 | 0.939 | 26.13 | 28.96 | 0.00% | 72 / 1 |
| Dashboard live burst | 64 | 8 | 1.172 | 137.18 | 188.32 | 0.00% | 128 / 7 |
| Public remote floor | 36 | 1 | 0.589 | 16.20 | 18.58 | 0.00% | 36 / 1 |
| Environmental history | 24 | 4 | 0.420 | 69.56 | 80.65 | 0.00% | 48 / 3 |
| RFID distinct cards | 8 | 1 | 0.170 | 20.87 | 23.30 | 0.00% | 8 / 1 |
| RFID same reader burst | 16 | 8 | 0.321 | 115.20 | 272.10 | 0.00% | 16 / 8 |
| RFID repeated-card burst | 8 | 8 | 0.120 | 93.84 | 116.79 | 0.00% | 8 / 8 |

## Observations and limits

- Both repeated-card bursts produced one check-in and seven controlled ignores. Each dataset finished with 25 open visits, consistent with the eight sequential and 16 concurrent distinct-card entries plus one repeated-card entry.
- Four-client authentication p95 was 406.90 ms and 422.79 ms, compared with 160.79 ms and 138.70 ms sequentially. Median libpq open time during the larger login burst was 15.63 ms. Password hashing and concurrent CPU scheduling contribute to the difference. A profiler would be needed to allocate the times precisely.
- Each live dashboard request opened two database connections, one for current credentials and one for the snapshot. In the larger run, eight clients raised the live-dashboard p95 from 28.96 ms to 188.32 ms and held up to seven database connections at once. The benchmark found no errors at this load.
- The same-reader RFID burst serialized on the reader row. Its p95 rose from 23.30 ms at one client to 272.10 ms at eight in the larger dataset. History p95 rose from 70.78 ms to 80.65 ms across the two dataset sizes. These single short runs do not establish a throughput ceiling.
- The rendered browser suite restored staff live data in 3,311 ms and the floor in 2,012 ms after simulated request failures were removed. Each is a single observed recovery. The suite verified one outstanding live poll while a response was held and verified that live polling stops on the member directory. [Browser scenarios](../tests/dashboard.test.cjs)

These measurements describe one isolated software run. Production worker configuration, WAN and TLS latency, hardware scanning and Wi-Fi, and competing production requests require their own measurements. The companion exact-package smoke exercised isolated HTTPS. Review production capacity and login ingress policies when the owner collects authorized operational evidence. [Physical test protocols](technical-evaluation.md)
