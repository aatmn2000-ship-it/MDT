pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}

dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}

rootProject.name = "MDT"

// Four release artifacts are produced from these two modules:
//   :user       -> Medical MDT AI        (APK + AAB)  com.institution.medmdt.user
//   :developer  -> MDT Developer Console (APK + AAB)  com.institution.medmdt.developer
include(":user")
include(":developer")
