# UG Monitor for Android

The app opens the aggregate gym-floor view without sign-in. Staff can sign in to view authenticated node status. Staff tokens live in memory for the current app session.

The Industrial Performance theme uses the Android system font, tabular figures for measurements, 6 dp corners, and action targets of at least 48 dp. The content is capped at 640 dp. The environmental readings sit side by side when at least 320 dp is available and 16 dp type scales to 22 dp or less. They stack at narrower widths and larger text sizes. Connection and data freshness indicators use text and icons alongside color. [Flutter design tokens](lib/monitor_theme.dart)

## Build a debug APK

Use Flutter 3.38.6 with Dart 3.10.7, a Java 17 or 21 JDK with `javac`, Android SDK 36, Build Tools 36.0.0, CMake 3.22.1 and NDK 28.2.13676358. The scaffold uses the checksum-pinned Gradle 8.14 wrapper. A clean build needs access to the Dart package repository, Gradle distribution and plugin repositories, Google Maven and Flutter engine artifacts.

```sh
flutter doctor -v
flutter pub get
flutter analyze
flutter test
flutter build bundle --debug
flutter build apk --debug --target-platform android-arm64 --split-per-abi
```

Run the commands inside `flutter_monitor`. The ARM64 debug APK output is `build/app/outputs/flutter-apk/app-arm64-v8a-debug.apk` with package ID `ph.ugfitness.monitor`. UG Monitor hides the debug banner in the presentation UI. The APK has Android Debug signing and requires a supported ARM64 device for owner review. Release distribution requires separate production signing and approval.

The default HTTPS target is the existing Azure application. For authorized isolated testing pass `--dart-define=UG_API_URL=https://YOUR_TEST_HOST` to `flutter run` or `flutter build`. Use a certificate trusted by the Android device. The member screen handles the earlier floor response while the candidate supplies a remote response without entrance feedback and with precise sample age.

## Patch 05 verified review APK

The integrated build `ug-monitor-patch05-arm64-debug.apk` uses source revision `7b9c7d33a8b33f989038d95abd3e6173c6c23df1` and SHA-256 `3c3d1cf90de620c51e56b2762e35338245ad5bb328822121ed199e415f87b3da`. Build Tools 36.0.0 verified Android Debug v2 signing for `ph.ugfitness.monitor`, label **UG Monitor**, version 1.0.0 (2001), ARM64, minimum API 24 and target API 36. Manifest inspection confirmed Internet access and the existing signature-protected receiver permission. Cleartext traffic and application backup are disabled. The archive integrity and checks of the 138 entries and bundled Dart input passed.

The offline compilation used cached dependencies, an isolated staging directory, and the same Flutter, Gradle and NDK pins described above. The split version code reports the review build. Plan the approved version code, signing key and target ABI coverage separately for distribution. The launcher icon and dark splash use the proposed UG Monitor treatment. [Integrated evidence and owner acceptance](../docs/release-candidate.md)

## Patch 04 verification

Flutter analysis completed with no issues and all 11 API and widget tests passed. The tests cover aggregate member privacy, staff access and expiry, network recovery, foreground refresh, large type on a 320 dp screen, and 48 dp touch targets. The before-and-after screenshots were rendered with Flutter at 390 × 915 dp with synthetic responses. Device installation and TalkBack checks are owner acceptance steps. [Development status](../DEVELOPMENT_STATUS.md)

## Previous debug build

Flutter analysis, nine API and widget tests and Dart debug bundle compilation passed with Flutter 3.38.6 and Dart 3.10.7. After `storage.googleapis.com` was allowed, Gradle retrieved `flutter_embedding_debug`, `armeabi_v7a_debug`, `arm64_v8a_debug` and `x86_64_debug` at version `1.0.0-78fc3012e45889657f72359b005af7beac47ba3d` over verified HTTPS and built the signed debug APK. [APK checksum and candidate revision](../DEVELOPMENT_STATUS.md)

## Verify the APK

```sh
apk=build/app/outputs/flutter-apk/app-arm64-v8a-debug.apk
android_tools="$ANDROID_HOME/build-tools/36.0.0"
"$android_tools/apksigner" verify --verbose --print-certs "$apk"
"$android_tools/aapt" dump badging "$apk"
"$android_tools/aapt" dump permissions "$apk"
"$android_tools/aapt" dump xmltree "$apk" AndroidManifest.xml
sha256sum "$apk"
```

Confirm an Android Debug signer, package `ph.ugfitness.monitor`, the Internet permission, and disabled cleartext traffic and backup. The manifest also declares the app's signature-protected receiver permission. Review the build inputs and inspected package for embedded credentials or private keys before distribution. The production URL is public application configuration. The app obtains staff credentials at sign-in and holds the issued staff token in memory.

## Prepare a non-debug Android build

The checked-in manifest identifies **UG Monitor** and uses its vector launcher icon. Package `ph.ugfitness.monitor` remains the installation identity. Use the pinned SDK, a clean reviewed checkout, the approved HTTPS endpoint and the owner's chosen increasing version code.

```sh
flutter pub get --enforce-lockfile
flutter build apk --release \
  --build-name "$UG_ANDROID_VERSION_NAME" --build-number "$UG_ANDROID_VERSION_CODE" \
  --dart-define="UG_API_URL=$UG_ANDROID_HTTPS_ENDPOINT"
```

The checked-in app Gradle configuration leaves the release signing key to the owner. Identify the generated unsigned release APK under `build/app/outputs` and use the owner-approved signing file and alias in a private operator terminal. Set `UG_ANDROID_UNSIGNED_APK` to that build's file path. Let Android Build Tools prompt for the key password. Keep signing files and passwords in the approved signing system.

```sh
android_tools="$ANDROID_HOME/build-tools/36.0.0"
"$android_tools/zipalign" -P 16 -f -v 4 "$UG_ANDROID_UNSIGNED_APK" ugfitness-monitor-aligned.apk
"$android_tools/apksigner" sign --ks "$UG_ANDROID_KEYSTORE" --ks-key-alias "$UG_ANDROID_KEY_ALIAS" \
  --out ugfitness-monitor-release.apk ugfitness-monitor-aligned.apk
"$android_tools/apksigner" verify --verbose --print-certs ugfitness-monitor-release.apk
"$android_tools/aapt" dump badging ugfitness-monitor-release.apk
"$android_tools/aapt" dump permissions ugfitness-monitor-release.apk
sha256sum ugfitness-monitor-release.apk
```

Verify the expected release signer fingerprint, package, version and permissions. Confirm the approved HTTPS configuration and the non-debug manifest, then test installation and refresh on a supported device. Android requires matching signing certificates for in-place upgrades. Use a clean test device or have the owner manage the transition from the installed debug build.

An APK signed with a test key is for controlled acceptance. Distribution requires the owner's approved signing process, recorded release fingerprint and approval. A Play distribution release uses the owner's app-bundle and Play App Signing process. The QA review verified the existing debug APK evidence, rendered a compact text-scaled Flutter widget with synthetic data, and prepared this release procedure. Owner signing and release installation remain pending. [Physical acceptance](../docs/owner-acceptance.md)
