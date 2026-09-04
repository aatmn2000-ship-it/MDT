plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    // Package identifier for the USER application. Change together with
    // INSTITUTION_NAMESPACE in gradle.properties when re-branding.
    namespace = "com.institution.medmdt.user"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.institution.medmdt.user"
        minSdk = 26
        targetSdk = 34
        versionCode = 1
        versionName = "0.1.0"

        // Endpoint is injected at build time. No API keys are shipped in the app.
        buildConfigField("String", "API_BASE_URL", "\"${project.findProperty("MDT_API_BASE_URL") ?: "https://mdt-api.institution.example.edu"}\"")
        buildConfigField("String", "INSTITUTION_NAME", "\"${project.findProperty("INSTITUTION_NAME") ?: "Example University Hospital"}\"")
        buildConfigField("boolean", "CERTIFICATE_PINNING_ENABLED", "false")
    }

    signingConfigs {
        // Release signing is wired from keystore.properties, which is NOT
        // committed. Protect the release keystore in your secret manager.
        create("release") {
            val keystoreProps = rootProject.file("keystore.properties")
            if (keystoreProps.exists()) {
                val props = java.util.Properties().apply { keystoreProps.inputStream().use { load(it) } }
                storeFile = file(props["storeFile"] as String)
                storePassword = props["storePassword"] as String
                keyAlias = props["keyAlias"] as String
                keyPassword = props["keyPassword"] as String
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
            signingConfig = signingConfigs.getByName("release")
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
    implementation("androidx.navigation:navigation-compose:2.8.1")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.5")
    implementation("androidx.security:security-crypto:1.1.0-alpha06")
    implementation("androidx.biometric:biometric:1.1.0")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.8.1")
    debugImplementation("androidx.compose.ui:ui-tooling")
}
