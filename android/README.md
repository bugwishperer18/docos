# DocOS for Android

This app opens the DocOS site full screen, using the phone's own browser. Android calls this a Trusted Web Activity. There is no tool code here, so a change to the site reaches the app without a new version.

A plain WebView would not work. Most tools answer a form with a file, and a WebView gives the app the address of that download but not the form, so the file is lost.

## Build

You need JDK 17 or later and the Android SDK, with `ANDROID_HOME` set to its folder.

```bash
cd android
./gradlew assembleDebug                                  # a test build
./gradlew assembleDebug -PdocosUrl=http://10.0.2.2:5001  # opens a copy on this computer, from the emulator
```

The site address is `docosUrl` in `gradle.properties`, and `ANDROID_APP_HOST` in `app.py` must match it. If the site moves, change both, raise `versionCode` in `app/build.gradle.kts`, and release a new version.

## Release

```bash
export ORG_GRADLE_PROJECT_docosKeystore=/absolute/path/to/docos-release.jks
export ORG_GRADLE_PROJECT_docosKeystorePassword=...
./gradlew assembleRelease
```

If your key's alias is not `docos`, set `ORG_GRADLE_PROJECT_docosKeyAlias` too. The key and its keystore must have the same password. To make a new one:

```bash
keytool -genkeypair -keystore docos-release.jks -storetype PKCS12 -alias docos -keyalg RSA -keysize 4096 -validity 10000 -dname "CN=DocOS"
```

The app is `app/build/outputs/apk/release/app-release.apk`. Raise `versionCode` for every release, and sign every release with the same key. Phones refuse an update signed with another key. Never commit the key or its password.

## The address bar

The app fills the screen only when the site confirms that the app belongs to it, at `/.well-known/assetlinks.json`. Until then, or if the check fails, everything works with an address bar at the top.

That file is `static/assetlinks.json`. It holds the app's name and the SHA-256 fingerprint of the signing key. To build the app for your own host, use your own `applicationId` and key, put both in the file, and set the two addresses above:

```bash
keytool -list -v -keystore docos-release.jks | grep SHA256
```

Google Play signs apps with a key of its own. If the app goes there, add that fingerprint, from Play Console, beside the first.

## Notices

The app includes [Android Browser Helper](https://github.com/GoogleChrome/android-browser-helper) and the AndroidX libraries, under the Apache License 2.0.
