# Patch 04 verification

The starting `main` tree at `6a76bc7` matched deployed source `3343ac2`. The redesign was exercised with synthetic records on loopback HTTP and HTTPS, disposable schemas in local PostgreSQL, and simulated responses for Flutter rendering. The before screenshots use the deployed source tree and the same fixture scenarios.

## Web behavior and packaging

- All 54 Python tests passed. The suite covers authentication, authorization, CSRF, membership rules, concurrent RFID transactions, walk-ins, alerts, deployment packaging and other backend regressions.
- All seven Chromium scenarios passed. Coverage includes session expiry, network recovery, keyboard focus between polling renders, management thresholds, membership and walk-in operations, public privacy, chart gaps and the table alternative. Both JavaScript entry points passed syntax checks.
- The original release still packages from its exact historical commit. The reviewed deployment archive includes the shared design tokens and analytics stylesheet in its explicit allowlist.

## Presentation and accessibility

Compare the synthetic browser and Flutter captures in `review.html` in the visual review ZIP. Browser evidence includes sign-in, the facility overview, member and walk-in workflows, history, devices, alerts, public TV and narrow layouts, loading, empty, stale and disconnected states. Android render evidence includes member, staff, sign-in, loading, empty and disconnected states.

Focus, feedback, field labels, chart units, data gaps, breakpoints and visual contrast were reviewed in the rendered interfaces as well as the source. The reported contrast ratios apply to the measured token combinations. [Design evaluation and contrast results](patch04-design.md)

## Acceptance boundaries

- Browser checks cover sampled Chromium views. Assistive-technology validation, TV viewing distance and device-specific rendering remain physical acceptance checks.
- Android screenshots use Flutter rendering with synthetic HTTP responses. Physical installation, device behavior, accessibility services and release signing remain owner checks.
- The record supports the adviser-directed ISO/IEC 25010:2011 evaluation. Record live observations and participant feedback in the approved owner evaluation. [Owner acceptance checklist](patch04-owner-review.md)
