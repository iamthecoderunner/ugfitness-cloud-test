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

Flutter analysis, nine API and widget tests and Dart debug bundle compilation passed with Flutter 3.38.6 and Dart 3.10.7. Gradle's `:app:checkDebugAarMetadata` requires `flutter_embedding_debug`, `armeabi_v7a_debug`, `arm64_v8a_debug` and `x86_64_debug` for version `1.0.0-78fc3012e45889657f72359b005af7beac47ba3d`. The current Cloud proxy returns HTTP 403 for the repository, and the prepared Gradle cache lacks those artifacts.

In the running development environment's **Network access → Restricted → Allowed hosts**, add the exact hostname `storage.googleapis.com` and retain the **Package managers** preset. The settings field applies per hostname. Gradle requests the approved path `https://storage.googleapis.com/download.flutter.io` over HTTPS. An approved cache of those exact Maven artifacts is also suitable.

## Verify the APK

```sh
apk=build/app/outputs/flutter-apk/app-debug.apk
android_tools="$ANDROID_HOME/build-tools/36.0.0"
"$android_tools/apksigner" verify "$apk"
"$android_tools/aapt" dump badging "$apk"
"$android_tools/aapt" dump xmltree "$apk" AndroidManifest.xml
sha256sum "$apk"
```

Confirm package `ph.ugfitness.monitor`, the Internet permission and disabled cleartext traffic. Review the build inputs and inspected package for embedded credentials or private keys before distribution. The production URL is public application configuration. The app obtains staff credentials at sign-in and holds the issued staff token in memory.
