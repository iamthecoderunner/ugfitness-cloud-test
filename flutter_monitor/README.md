# UG Fitness Monitor for Android

The app opens the aggregate gym-floor view without sign-in. Staff can sign in to view authenticated node status. Staff tokens live in memory for the current app session.

## Build a debug APK

Use Flutter 3.38.6 with Dart 3.10.7, Java 17 or 21, and the Android SDK and build tools reported by `flutter doctor -v`. The scaffold targets Android SDK 36 and uses the checksum-pinned Gradle 8.14 wrapper. A clean build needs access to the Dart package repository, Gradle distribution and plugin repositories, Google Maven and Flutter engine artifacts.

```sh
flutter doctor -v
flutter pub get
flutter analyze
flutter test
flutter build apk --debug
```

Run the commands inside `flutter_monitor`. The debug APK output is `build/app/outputs/flutter-apk/app-debug.apk` with package ID `ph.ugfitness.monitor`. Release distribution requires separate production signing and approval.

The default HTTPS target is the existing Azure application. For authorized isolated testing pass `--dart-define=UG_API_URL=https://YOUR_TEST_HOST` to `flutter run` or `flutter build`. Use a certificate trusted by the Android device. The member screen handles the earlier floor response while the candidate supplies a remote response without entrance feedback and with precise sample age.
