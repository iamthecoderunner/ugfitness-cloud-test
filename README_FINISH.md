# UG Fitness setup and operation

UG Fitness uses a Flask and PostgreSQL cloud backend, an authenticated staff dashboard, two ESP32 nodes, a limited public floor display and a Flutter Android monitor.

- Set up synthetic testing with the isolated PostgreSQL fixture. Use the review revision and the exact ZIP smoke when rehearsing release behavior. [Release rehearsal](docs/release-rehearsal.md)
- Review signing configuration, dependency versions, PostgreSQL compatibility and the manual deployment procedure with the authorized operator. [Release candidate](docs/release-candidate.md)
- Configure and verify RFID-01 and COMFORT-01 through the authorized firmware and device credential procedure. Use the actual node hardware and approved network for physical acceptance. [Operations manual](docs/operations-manual.md) · [Credential rotation](docs/security-review.md)
- Follow the pinned Android build instructions for an ARM64 review APK or an owner-signed release. [UG Monitor](flutter_monitor/README.md)

The temporary-card workflow registers a unique UID, assigns it to a walk-in, and returns the card to the available pool after checkout. The database starts with prototype crowd maxima of 5 and 10. Use gym or adviser-approved thresholds when describing acceptance. [System reference](docs/system-reference.md)

Earlier setup commands and automatic deployment instructions are preserved in Git history. [Historical setup](https://github.com/iamthecoderunner/ugfitness-cloud-test/blob/09ef8eb65b73039ba5b8baf508bd97b7bff3d4c9/README_FINISH.md)
