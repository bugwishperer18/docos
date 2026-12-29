# DocOS for Android

This app runs the DocOS tools on the phone itself, in Kotlin. It has no permission to use the internet, so Android keeps it from sending a file anywhere. It also works without a connection.

It has the tools of the site, except Word and PowerPoint conversion and Watch Folder. It adds Scan, which photographs papers, straightens them, and can make their text searchable.

## How it is built

- `engine/` does the work on files and knows nothing about screens. PdfBox-Android edits PDFs, PDFium draws and reads them, and Tesseract recognizes text.
- `DocosModel.kt` holds what the person added and chose, and runs one job at a time. `Tool.kt` lists the tools.
- `ui/` holds the screens, in Jetpack Compose. A stamp, signature, or page number is drawn on the preview and in the file by the same code.
- `ui/Theme.kt`, `ui/Parts.kt`, and `ui/Sheet.kt` carry the site's design: its colors, font, controls, and the lost-umbrella notice that acts out each tool. They follow `static/app.css` and `templates/_sheet.html`, so change them together. The notice stands still when animations are off in the phone's settings.
- `assets/tessdata/` holds the English and Nepali text recognition data, from [tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast). The fonts come from `fonts/` at the top of the repository.

The app copies a file into its own cache while a tool is open. It deletes that copy when the person leaves the tool. A file that they shared stays five minutes longer, so that the other app can read it. Every start clears what is left, except a scan that was waiting for the camera app when Android stopped DocOS. A job keeps running only while Android keeps the app open.

Limits: 300 MB for each file, 2,000 pages, and 25 files in a batch. Text recognition needs a 64-bit phone, because Tesseract's packages have no 32-bit ARM build.

## Build

You need JDK 21 and the Android SDK, with `ANDROID_HOME` set to its folder.

```bash
cd android
./gradlew assembleDebug lintDebug
```

## Test

With an emulator running, or a phone connected:

```bash
./gradlew connectedDebugAndroidTest
```

`EngineTest` runs every tool on real files and reads the results back. `ScreenTest` uses every tool through its screen, from an added file to the saved one. `app/src/androidTest/make_fixtures.py` makes the PDFs that they use.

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

## Version 1.0.0

Version 1.0.0 only opened the DocOS site full screen. Version 2.0.0 installs over it as an update. The site still answers at `/.well-known/assetlinks.json` with `static/assetlinks.json`, so that a phone with 1.0.0 shows no address bar. Both can go once nobody uses 1.0.0.

## Notices

The licenses of everything inside the app are in `app/src/main/assets/licenses.txt`. The app shows them at the bottom of its first screen. Update that file when you add or change a library.
