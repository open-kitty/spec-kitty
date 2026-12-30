// spec-kitty-execution: the execution domain's service(s) and contracts. First increment: undertaking custody.
pluginManagement {
    repositories {
        gradlePluginPortal()
        mavenCentral()
    }
}

dependencyResolutionManagement {
    repositoriesMode = RepositoriesMode.FAIL_ON_PROJECT_REPOS
    repositories {
        mavenCentral()
    }
}

rootProject.name = "spec-kitty-execution"

// The framework-free custody domain and its JGit adapter.
include(":custody-core")
// The Spring Boot deployable: launcher, guards, HTTP adapter. Builds undertaking-custody-api-<version>.jar.
include(":custody-api")
