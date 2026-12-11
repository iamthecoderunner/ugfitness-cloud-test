# UG Fitness development

Complete and verify the IoT-based facility monitoring and member verification capstone for Underground Fitness Gym. Preserve the Flask and PostgreSQL backend, the staff dashboard, the privacy-limited floor display, both ESP32 nodes and the Flutter Android monitor. Azure App Service and PostgreSQL host production. Use isolated services for development and synthetic testing.

Use `development/defense-readiness` for this release candidate. Preserve repository history, commit verified increments and update `DEVELOPMENT_STATUS.md` at each checkpoint. Prefer additive database changes, consistent transactions and backwards-compatible device and API contracts. Verify through normal application entry points. Use real isolated PostgreSQL for transactional behavior and a rendered browser for interface verification where available.

Keep production Azure, production PostgreSQL, `main`, deployment workflows and physical hardware outside development operations. Production mutations, password resets, secret rotation, firmware reflashing and deployment require separate owner authorization. Keep credentials, private configuration, passwords and member data out of change sets and evidence.

Evaluate technical readiness against the eight ISO/IEC 25010:2011 product quality characteristics and use ISO/IEC 27400:2022 as supplementary IoT security and privacy guidance. Record the source and conditions of every result. Keep synthetic, physical, production and respondent evidence distinct. Reserve physical acceptance, participant evaluation and adviser approval for actual verification. Claims of certification require independent evidence.
