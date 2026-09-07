import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

android {
    // Package identifier for the DEVELOPER application. Separate package,
    // separate signing key from the user app (plan section 22).
    namespace = "com.institution.medmdt.developer"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.institution.medmdt.developer"
        minSdk = 26
        // Google Play requires new apps and updates to target a recent API level.
        targetSdk = 35
        versionCode = (project.findProperty("MDT_VERSION_CODE") as String?)?.toInt() ?: 1
        versionName = (project.findProperty("MDT_VERSION_NAME") as String?) ?: "0.1.0"

        buildConfigField("String", "API_BASE_URL", "\"${project.findProperty("MDT_API_BASE_URL") ?: "https://mdt-api.institution.example.edu"}\"")
    }

    // Separate keystore from the user app: the developer console can disable
    // the entire platform, so its signing key must not be shared (plan s.22).
    val keystoreProps = rootProject.file("keystore.developer.properties")
    val hasReleaseKeystore = keystoreProps.exists()

    signingConfigs {
        if (hasReleaseKeystore) {
            create("release") {
                val props = Properties().apply { keystoreProps.inputStream().use { load(it) } }
                storeFile = rootProject.file(props["storeFile"] as String)
                storePassword = props["storePassword"] as String
                keyAlias = props["keyAlias"] as String
                keyPassword = props["keyPassword"] as String
                enableV1Signing = true
                enableV2Signing = true
                enableV3Signing = true
            }
        }
    }

    buildTypes {
        debug {
            applicationIdSuffix = ".debug"
            isMinifyEnabled = false
        }
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            signingConfig = if (hasReleaseKeystore) {
                signingConfigs.getByName("release")
            } else {
                logger.warn(
                    "MDT: keystore.developer.properties not found — signing :developer release with the " +
                        "DEBUG key. This build CANNOT be uploaded to Google Play."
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
}

dependencies {
    val composeBom = platform("androidx.compose:compose-bom:2024.09.03")
    implementation(composeBom)
    implementation("androidx.activity:activity-compose:1.9.1")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended")
    implementation("androidx.navigation:navigation-compose:2.8.1")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.5")
    implementation("androidx.security:security-crypto:1.1.0-alpha06")
    implementation("androidx.biometric:biometric:1.1.0")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.11.0")
    debugImplementation("androidx.compose.ui:ui-tooling")
}
