plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// Optional stable signing key so each CI build can be installed over the previous one.
// CI writes it from the DEBUG_KEYSTORE_BASE64 secret; without it the default
// per-machine debug key is used (then you must uninstall before installing a newer APK).
val stableKeystore = rootProject.file("keystore/debug.jks")
fun envOr(name: String, default: String): String =
    System.getenv(name)?.takeIf { it.isNotBlank() } ?: default

android {
    namespace = "dev.agentview.app"
    compileSdk = 34

    defaultConfig {
        applicationId = "dev.agentview.app"
        minSdk = 26
        targetSdk = 34
        versionCode = envOr("GITHUB_RUN_NUMBER", "1").toInt()
        versionName = "1.0.${envOr("GITHUB_RUN_NUMBER", "0")}"
        // Oldest WebView/Chrome major version the T3 Code web bundle targets
        // (apps/web/vite.config.ts in pingdotgg/t3code builds for chrome111).
        buildConfigField("int", "MIN_WEBVIEW_MAJOR", "111")
    }

    signingConfigs {
        if (stableKeystore.exists()) {
            create("stable") {
                storeFile = stableKeystore
                storePassword = envOr("DEBUG_KEYSTORE_PASSWORD", "android")
                keyAlias = envOr("DEBUG_KEY_ALIAS", "androiddebugkey")
                keyPassword = envOr("DEBUG_KEY_PASSWORD", envOr("DEBUG_KEYSTORE_PASSWORD", "android"))
            }
        }
    }

    buildTypes {
        debug {
            if (stableKeystore.exists()) {
                signingConfig = signingConfigs.getByName("stable")
            }
        }
        release {
            isMinifyEnabled = false
        }
    }

    buildFeatures {
        buildConfig = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
}

dependencies {
    implementation("androidx.swiperefreshlayout:swiperefreshlayout:1.1.0")
}
