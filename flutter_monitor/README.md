# UG Fitness Monitor for Android

The app opens the aggregate gym-floor view without sign-in. Staff can sign in to view authenticated node status. Staff tokens live in memory for the current app session.

## Build a debug APK

Use Flutter 3.38.6 with Dart 3.10.7, a Java 17 or 21 JDK with `javac`, Android SDK 36, Build Tools 36.0.0 and NDK 28.2.13676358. The scaffold uses the checksum-pinned Gradle 8.14 wrapper. A clean build needs access to the Dart package repository, Gradle distribution and plugin repositories, Google Maven and Flutter engine artifacts.

```sh
flutter doctor -v
flutter pub get
flutter analyze
flutter test
flutter build bundle --debug
flutter build apk --debug
```

Run the commands inside `flutter_monitor`. The debug APK output is `build/app/outputs/flutter-apk/app-debug.apk` with package ID `ph.ugfitness.monitor`. Release distribution requires separate production signing and approval.

The default HTTPS target is the existing Azure application. For authorized isolated testing pass `--dart-define=UG_API_URL=https://YOUR_TEST_HOST` to `flutter run` or `flutter build`. Use a certificate trusted by the Android device. The member screen handles the earlier floor response while the candidate supplies a remote response without entrance feedback and with precise sample age.

## Cloud build status

Flutter analysis, eight API and widget tests and debug Dart bundle compilation passed with Flutter 3.38.6 and Dart 3.10.7. APK packaging reached Gradle `:app:checkDebugAarMetadata` and received HTTP 403 from `https://storage.googleapis.com/download.flutter.io` while resolving `flutter_embedding_debug` and the `armeabi_v7a_debug`, `arm64_v8a_debug` and `x86_64_debug` artifacts for version `1.0.0-78fc3012e45889657f72359b005af7beac47ba3d`. Use a build environment with approved access to that repository or an approved cache of the exact artifacts.
