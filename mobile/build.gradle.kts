// Root build file. Plugins are declared here and applied per module.
plugins {
    id("com.android.application") version "8.5.2" apply false
    id("org.jetbrains.kotlin.android") version "2.0.20" apply false
    // Required from Kotlin 2.0: the Compose compiler ships as its own plugin
    // and is versioned in lockstep with Kotlin.
    id("org.jetbrains.kotlin.plugin.compose") version "2.4.10" apply false
}

tasks.register<Delete>("clean") {
    delete(rootProject.layout.buildDirectory)
}
