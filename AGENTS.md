# UG Fitness development

## Required Git identity check

Apply this rule in both UG Fitness repositories, including temporary clones and checkouts in newly created Cloud workspaces. From each repository root, set the repository-local identity before creating commits:

```sh
git config --local --replace-all user.name "Gio Malcolm P. Ilas"
git config --local --replace-all user.email "144456169+iamthecoderunner@users.noreply.github.com"
```

GitHub verified this no-reply address for `iamthecoderunner`.

Immediately before every commit, run both checks from the same checkout and shell you will use to commit:

```sh
git var GIT_AUTHOR_IDENT
git var GIT_COMMITTER_IDENT
```

Both lines must begin with `Gio Malcolm P. Ilas <144456169+iamthecoderunner@users.noreply.github.com>` followed by Git’s timestamp and time zone. If either command fails or either identity differs, stop before committing. Correct the repository settings or any author or committer overrides, then run both checks again.

Complete and verify the IoT-based facility monitoring and member verification capstone for Underground Fitness Gym. Preserve the Flask and PostgreSQL backend, the staff dashboard, the privacy-limited floor display, both ESP32 nodes and the Flutter Android monitor. Azure App Service and PostgreSQL host production. Use isolated services for development and synthetic testing.

Use `development/defense-readiness` for this release candidate. Preserve repository history, commit verified increments and update `DEVELOPMENT_STATUS.md` at each checkpoint. Prefer additive database changes, consistent transactions and backwards-compatible device and API contracts. Verify through normal application entry points. Use real isolated PostgreSQL for transactional behavior and a rendered browser for interface verification where available.

Keep production Azure, production PostgreSQL, `main`, deployment workflows and physical hardware outside development operations. Production mutations, password resets, secret rotation, firmware reflashing and deployment require separate owner authorization. Keep credentials, private configuration, passwords and member data out of change sets and evidence.

The De La Salle University – Dasmariñas adviser requires live cloud-hosted operation and ISO/IEC 25010:2011 evaluation. Evaluate functional suitability, performance efficiency, compatibility, usability, reliability, security, maintainability and portability. Use ISO/IEC 27400:2022 as supplementary IoT security and privacy guidance. Record the source and conditions of every result. Keep synthetic, physical, production and respondent evidence distinct. Reserve physical acceptance, participant evaluation and adviser approval for actual verification. Claims of certification require independent evidence.
