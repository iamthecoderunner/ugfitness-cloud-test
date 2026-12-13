# UG Fitness integrated release candidate

`release/integrated-defense-candidate` preserves Patch 03 at `22c7d68292ea001b1f6253a8a218c6e867c44344` and Patch 04 at `e7967f7e9bf91027b7e7db228c3c7201873a041d`. Merge `0978ce097f56e0f72abfc770911e60485244efdc` retained both parents and combined their status entries. The baseline `main` tree at `6a76bc758f792a66716bb169f9876b05bdd88ff4` matches the owner-reported deployed `3343ac2`. The candidate runtime checkpoint is `7b9c7d33a8b33f989038d95abd3e6173c6c23df1`. Match the final full SHA, exact ZIP and private artifact record to the integration draft.

## Completed and verified

| Verification | Result and conditions |
| --- | --- |
| Python, isolated PostgreSQL | 56 passed, zero failures or skips. Covers role and session boundaries, CSRF, recovery, member eligibility, duplicate and concurrent transactions, walk-in assignment, corrections, alerts, node status, history, exact packaging and release gates. PostgreSQL 17.12 used disposable schemas. |
| JavaScript and Chromium | Both JS entry points passed syntax checks. Eight Chromium scenarios passed, zero failures or skips. Included membership and walk-ins, focus during polling, role controls, isolated connection recovery, privacy, sparse and missing observations, dense and identical observations, extreme valid readings and stale history. |
| Exact-package rehearsal | 26 HTTPS checks passed with zero failures or skips. The harness verified committed bytes, served revision, protected and public responses, and synthetic device heartbeat in the unpacked review ZIP. |
| Render and accessibility | 21 candidate browser screenshots and ten viewport observations. Zero page errors and zero axe violations in six sampled views. Chromium verified 320 CSS px with doubled text and full-frame 1080p and 720p floor views. Manual review checked labels, contrast, keyboard behavior, layout and the preserved Industrial Performance direction. The history table now shows averages to two decimal places. |
| Android | Flutter 3.38.6 analysis found no issues. All 11 API and widget tests passed. Tested refresh, foreground state, failure recovery, bearer expiry, text scaling and touch targets with synthetic fixtures. The integrated ARM64 review APK built offline and passed signature, manifest, archive and checksum checks. |
| Firmware | Firmware source matches the earlier compiled Patch 03 tree. The host RFID fixture passed idle heartbeat, simulated reconnect, duplicate and ambiguous-response cases. The owner reports secure uploads and authenticated traffic from both physical devices. The reported COMFORT-01 sample was 26.61 °C and 46.98% RH. |
| Performance | 432 measured loopback requests had zero unexpected outcomes. Both synthetic histories finished with 25 open visits. The report includes request median/p95, database planning and execution time, concurrency and browser recovery observations. [Benchmark measurements](performance-benchmarks.md) |
| Security | Redacted Git history scan, dependency advisory lookup and isolated authorization and privacy tests completed. See the audit for scoped findings and owner verification. [Security report](security-review.md) |

### Reproducible checks

Use Python 3.14 with the pinned requirements, Node and Playwright with Chromium, and the pinned Flutter 3.38.6 SDK. Supply `UG_TEST_DATABASE_URL` privately for a database named `ugfitness_test` on an explicit loopback port. The fixture creates and removes a disposable schema for each case. Set `UG_TEST_PYTHON` to the local virtual environment Python for the browser harness. Run the smoke check with the full SHA from the draft or private release receipt.

```sh
python -m unittest discover -s tests -v
node --check static/dashboard.js
node --check static/floor.js
node --test tests/dashboard.test.cjs
python -m tests.loopback_smoke --commit "$CANDIDATE"
python -m tests.benchmark_isolated
```

The Android commands ran in a temporary copy of the committed Flutter project with the cached SDK and dependencies. The analysis server used an explicit writable `ANALYZER_STATE_LOCATION_OVERRIDE`.

```sh
flutter pub get --offline --enforce-lockfile
flutter analyze --no-pub
flutter test --no-pub -r expanded
```

The ARM64 build ran an offline `:app:assembleDebug` with `-Ptarget-platform=android-arm64 -Psplit-per-abi=true -Pandroid.injected.build.abi=arm64-v8a -Ptarget=lib/main.dart` in the committed source copy. The private handoff contains `ug-monitor-patch05-arm64-debug.apk`, built at `7b9c7d33a8b33f989038d95abd3e6173c6c23df1`, and checksum `3c3d1cf90de620c51e56b2762e35338245ad5bb328822121ed199e415f87b3da`. Package `ph.ugfitness.monitor` uses version 1.0.0 (2001), Android Debug v2 signing, ARM64, minimum API 24 and target API 36. The launcher label is UG Monitor. [Android build and review details](../flutter_monitor/README.md)

The archived evidence includes the command results, synthetic browser and Flutter captures, the benchmark data and version checks. The browser comparison uses the archived deployed source and the integrated source with equivalent fixture scenarios. The Flutter captures use the same app source as the integrated branch, with synthetic HTTP responses and Android-sized layouts.

## Static review findings

- The integrated release helper now requires the published integration branch and verifies the packaged revision recorded in the prior manual run as well as the matching `main` tree. The manual-only workflow and main-branch job gates passed local checks. [Release rehearsal](release-rehearsal.md)
- The reviewed CSS and templates preserve the near-black presentation, visible focus and explicit labels for advisory and freshness. The lime accent and text wordmark remain proposed design choices. [Design tokens and comparison](patch04-design.md)
- The shared device key, copied-token lifetime, ingress throttling and effective database SSL settings remain operational considerations. [Security audit](security-review.md)

## Execution limits and acceptance

The Cloud session limit blocked earlier attempts before the requested files were visible. The existing workspace recovered and supported the development checks in this record. The direct Actions storage download of the baseline artifact was blocked, and exact local reconstruction matched the verified prior ZIP.

Physical sensor error, installed-device recovery, production readiness and respondent or adviser evidence remain open. A new working firmware configuration is unnecessary for this candidate. The Windows runbook describes separately approved production promotion, deployment, recovery and rollback. [Owner acceptance gates](owner-acceptance.md) · [Windows runbook](windows-owner-execution.md) · [Defense sequence and panel questions](defense-demo.md)
