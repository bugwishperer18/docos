plugins {
    id("com.android.application")
}

val docosUrl = providers.gradleProperty("docosUrl").get()
val docosKeystore = providers.gradleProperty("docosKeystore")
val docosKeystorePassword = providers.gradleProperty("docosKeystorePassword")
val docosKeyAlias = providers.gradleProperty("docosKeyAlias").orElse("docos")

android {
    namespace = "io.github.bugwishperer18.docos"
    compileSdk = 36

    defaultConfig {
        applicationId = "io.github.bugwishperer18.docos"
        minSdk = 26
        targetSdk = 36
        versionCode = 1
        versionName = "1.0.0"

        resValue("string", "docos_url", docosUrl)
        // Says which site this app belongs to. The site answers with /.well-known/assetlinks.json.
        resValue(
            "string",
            "asset_statements",
            """[{\"relation\": [\"delegate_permission/common.handle_all_urls\"], \"target\": {\"namespace\": \"web\", \"site\": \"$docosUrl\"}}]""",
        )
    }

    buildFeatures {
        resValues = true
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
        release {
            // Without the key, Gradle builds an unsigned APK, which Android refuses to install.
            signingConfig = signingConfigs.findByName("release")
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"))
        }
    }

    lint {
        warningsAsErrors = true
        // Dependabot reports new versions. A build should not start failing because one came out.
        disable += setOf("GradleDependency", "AndroidGradlePluginVersion", "NewerVersionAvailable", "OldTargetApi")
        // allowBackup is off, and the app has no documents or settings of its own to protect.
        disable += "DataExtractionRules"
    }
}

dependencies {
    implementation("com.google.androidbrowserhelper:androidbrowserhelper:2.8.0")
}
