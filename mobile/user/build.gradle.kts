import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

android {
    // Package identifier for the USER application. Change together with
    // INSTITUTION_NAMESPACE in gradle.properties when re-branding.
    namespace = "com.institution.medmdt.user"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.institution.medmdt.user"
        minSdk = 26
        // Google Play requires new apps and updates to target a recent API
        // level. 35 (Android 15) satisfies the current requirement window.
        targetSdk = 35
        // Overridable from CI so a tagged release can stamp a unique code
        // without editing this file (Play rejects duplicate versionCodes).
        versionCode = (project.findProperty("MDT_VERSION_CODE") as String?)?.toInt() ?: 1
        versionName = (project.findProperty("MDT_VERSION_NAME") as String?) ?: "0.1.0"

        // Endpoint is injected at build time. No API keys are shipped in the app.
        buildConfigField("String", "API_BASE_URL", "\"${project.findProperty("MDT_API_BASE_URL") ?: "https://mdt-api.institution.example.edu"}\"")
        buildConfigField("String", "INSTITUTION_NAME", "\"${project.findProperty("INSTITUTION_NAME") ?: "Example University Hospital"}\"")
        buildConfigField("boolean", "CERTIFICATE_PINNING_ENABLED", "false")
    }

    // Release signing is wired from keystore.properties, which is NOT
    // committed. Protect the release keystore in your secret manager.
    // Generate one with scripts/generate-keystores.sh.
    val keystoreProps = rootProject.file("keystore.properties")
    val hasReleaseKeystore = keystoreProps.exists()

    signingConfigs {
        if (hasReleaseKeystore) {
            create("release") {
                val props = Properties().apply { keystoreProps.inputStream().use { load(it) } }
                storeFile = rootProject.file(props["storeFile"] as String)
                storePassword = props["storePassword"] as String
                keyAlias = props["keyAlias"] as String
                keyPassword = props["keyPassword"] as String
                // v1 is required for API < 24 only; minSdk is 26, but keeping
                // both keeps `apksigner verify` output unambiguous.
                enableV1Signing = true
                enableV2Signing = true
                enableV3Signing = true
            }
        }
    }

    buildTypes {
        debug {
            applicationIdSuffix = ".debug"
            versionNameSuffix = "-debug"
            isMinifyEnabled = false
        }
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            // With a real keystore -> upload-ready, Play-acceptable artifacts.
            // Without one -> fall back to the debug key so internal testers can
            // still install the build. Debug-signed output is INSTALLABLE BUT
            // NOT UPLOADABLE to Play; the CI release job asserts a real key.
            signingConfig = if (hasReleaseKeystore) {
                signingConfigs.getByName("release")
            } else {
                logger.warn(
                    "MDT: keystore.properties not found — signing :user release with the DEBUG key. " +
                        "This build CANNOT be uploaded to Google Play. Run scripts/generate-keystores.sh."
                )
                signingConfigs.getByName("debug")
            }
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
    buildFeatures {
        compose = true
        buildConfig = true
    }

    // Separate APKs/AABs per ABI are handled by the bundle/split configuration
    // in CI; both the APK (testing) and AAB (store) are produced per release.
}

dependencies {
    val composeBom = platform("androidx.compose:compose-bom:2024.09.03")
    implementation(composeBom)
    implementation("androidx.activity:activity-compose:1.9.1")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.navigation:navigation-compose:2.10.0")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.5")
    implementation("androidx.security:security-crypto:1.1.0-alpha06")
    implementation("androidx.biometric:biometric:1.1.0")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.8.1")
    debugImplementation("androidx.compose.ui:ui-tooling")
}
