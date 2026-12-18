# Patch 04 verification

The starting `main` tree at `6a76bc7` matched deployed source `3343ac2`. The redesign was exercised with synthetic records on loopback HTTP and HTTPS, disposable schemas in local PostgreSQL, and simulated responses for Flutter rendering. The before screenshots use the deployed source tree and the same fixture scenarios.

## Web behavior and packaging

- All 54 Python tests passed. The suite covers authentication, authorization, CSRF, membership rules, concurrent RFID transactions, walk-ins, alerts, deployment packaging and other backend regressions.
- All seven Chromium scenarios passed. Coverage includes session expiry, network recovery, keyboard focus between polling renders, management thresholds, membership and walk-in operations, public privacy, chart gaps and the table alternative. Both JavaScript entry points passed syntax checks.
- All 26 loopback HTTPS smoke checks passed for the exact packaged candidate. The reviewed deployment archive includes the shared design tokens and analytics stylesheet in its explicit allowlist. The original release still packages from its exact historical commit.

## Presentation and accessibility

Compare the synthetic browser and Flutter captures in `review.html` in the visual review ZIP. The browser captures include 18 baseline and 21 candidate images. They cover sign-in, the facility overview, member and walk-in workflows, history, devices, alerts, public TV and narrow layouts, loading, empty, stale and disconnected states. The Flutter captures include three baseline and seven candidate images covering member, staff, sign-in, loading, empty, stale and disconnected states.

Chromium reported zero JavaScript page errors in the render run. Axe-core detected zero rule violations across six sampled A/AA browser views. The 320 CSS px staff overview fits at 200% text after correcting a wordmark overflow. The floor display fits 1920 × 1080 and 1280 × 720. Focus survived a polling replacement and returned to the trigger after closing the confirmation dialog. Canvas chart labels, gaps, and selected foreground and surface contrasts were inspected separately. [Design evaluation and contrast results](patch04-design.md)

## Flutter verification

Flutter 3.38.6 analysis reported zero issues, and all 11 tests passed. The suite exercises token and privacy boundaries, expiry and recovery, responsive layout at 320 dp with 1.6× text, and 48 dp actions.

The `ug-monitor-patch04-arm64-debug.apk` review build uses source at `1179e6ac5f3d57fdaed9e8f5ed5730fb96e1c621`. Android Debug v2 verification passed for package `ph.ugfitness.monitor`, label `UG Monitor`, version `1.0.0` (2001), ARM64, minimum SDK 24 and target SDK 36. Manifest inspection confirmed Internet access and the existing signature-protected receiver permission, with cleartext and backup disabled. Archive integrity and the scan of 138 entries for private configuration and credential markers passed.

APK SHA-256 `60aaf1b53213618e851874676522be33a2252cdeaaabd6a4aa028349a8382b2f`.

## Acceptance boundaries

- Browser checks cover sampled Chromium views. Assistive-technology validation, TV viewing distance and device-specific rendering remain physical acceptance checks.
- Android screenshots use Flutter rendering with synthetic HTTP responses. Physical installation, device behavior, accessibility services and release signing remain owner checks.
- The record supports the adviser-directed ISO/IEC 25010:2011 evaluation. Record live observations and participant feedback in the approved owner evaluation. [Owner acceptance checklist](patch04-owner-review.md)
