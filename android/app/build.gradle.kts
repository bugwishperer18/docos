plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.plugin.compose")
}

val docosKeystore = providers.gradleProperty("docosKeystore")
val docosKeystorePassword = providers.gradleProperty("docosKeystorePassword")
val docosKeyAlias = providers.gradleProperty("docosKeyAlias").orElse("docos")

android {
    namespace = "io.github.bugwishperer18.docos"
    compileSdk {
        version = release(37) { minorApiLevel = 1 }
    }

    defaultConfig {
        applicationId = "io.github.bugwishperer18.docos"
        minSdk = 26
        targetSdk = 36
        versionCode = 2
        versionName = "2.0.0"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    buildFeatures {
        compose = true
    }

    signingConfigs {
        if (docosKeystore.isPresent) {
            create("release") {
                storeFile = file(docosKeystore.get())
                storePassword = docosKeystorePassword.get()
                keyAlias = docosKeyAlias.get()
                keyPassword = docosKeystorePassword.get()
            }
        }
    }

    buildTypes {
        debug {
            // The emulator on a computer.
            ndk { abiFilters += listOf("arm64-v8a", "x86_64") }
        }
        release {
            // Tesseract has no build for armeabi-v7a, so OCR says that it is missing on 32-bit phones.
            ndk { abiFilters += listOf("arm64-v8a", "armeabi-v7a") }
            // Without the key, Gradle builds an unsigned APK, which Android refuses to install.
            signingConfig = signingConfigs.findByName("release")
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
    }

    sourceSets {
        // The site's fonts, which cover Nepali.
        getByName("main").assets.directories.add("../../fonts")
    }

    packaging {
        // Tesseract's jar also holds its command line program. Android refuses to install an app with it.
        jniLibs.excludes += "lib/*/tesseract"
        resources.excludes += setOf("lib/*/tesseract", "lib/*/include/**", "lib/*/lib/**", "META-INF/native-image/**", "META-INF/versions/**")
    }

    lint {
        warningsAsErrors = true
        // Dependabot reports new versions. A build should not start failing because one came out.
        disable += setOf("GradleDependency", "AndroidGradlePluginVersion", "NewerVersionAvailable", "OldTargetApi")
        // allowBackup is off, and the app keeps no documents or settings.
        disable += "DataExtractionRules"
        // Only a matter of taste.
        disable += "UseKtx"
        // Bouncy Castle has network code that nothing here calls, and the app may not use the internet.
        disable += "TrustAllX509TrustManager"
        // Chromebooks run the ARM build.
        disable += "ChromeOsAbiSupport"
    }
}

val tesseract = "5.5.2-1.5.13"
val leptonica = "1.87.0-1.5.13"
val javacpp = "1.5.13"

dependencies {
    implementation(platform("androidx.compose:compose-bom:2026.12.00"))
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.foundation:foundation")
    implementation("androidx.activity:activity-compose:1.13.1")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.11.1")
    implementation("androidx.exifinterface:exifinterface:1.4.2")

    // Reads and writes PDFs.
    implementation("com.tom-roush:pdfbox-android:2.0.27.0")
    // PdfBox asks for 1.72, which has known faults.
    implementation("org.bouncycastle:bcprov-jdk15to18:1.87")
    implementation("org.bouncycastle:bcpkix-jdk15to18:1.87")
    implementation("org.bouncycastle:bcutil-jdk15to18:1.87")
    // Draws pages and reads their text. The same engine as the site and Chrome.
    implementation("io.legere:pdfiumandroid:2.0.3")
    // OCR.
    implementation("org.bytedeco:javacpp:$javacpp")
    implementation("org.bytedeco:leptonica:$leptonica")
    implementation("org.bytedeco:tesseract:$tesseract")
    for (abi in listOf("android-arm64", "android-x86_64")) {
        implementation("org.bytedeco:javacpp:$javacpp:$abi")
        implementation("org.bytedeco:leptonica:$leptonica:$abi")
        implementation("org.bytedeco:tesseract:$tesseract:$abi")
    }

    debugImplementation("androidx.compose.ui:ui-test-manifest")
    androidTestImplementation(platform("androidx.compose:compose-bom:2026.12.00"))
    androidTestImplementation("androidx.compose.ui:ui-test-junit4")
    androidTestImplementation("androidx.test.ext:junit:1.3.0")
    androidTestImplementation("androidx.test:runner:1.7.0")
}
