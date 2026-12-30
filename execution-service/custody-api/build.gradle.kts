// The deployable: undertaking-custody-api-<version>.jar (LAUNCH.md). The contract document is packaged and served as written.
plugins {
    alias(libs.plugins.spring.boot)
}

dependencies {
    implementation(platform(libs.spring.boot.bom))
    implementation(project(":custody-core"))
    implementation(libs.spring.boot.starter.web)

    testImplementation(platform(libs.spring.boot.bom))
    testImplementation(libs.spring.boot.starter.test)
    testImplementation(libs.jgit)
    testRuntimeOnly(libs.junit.platform.launcher)
}

tasks.test {
    // JGit, as the fixtures use it, saves what it measures of a file system under the user's XDG configuration
    // directory. The tests never write to the real one.
    val xdg = layout.buildDirectory.dir("test-xdg")
    environment("XDG_CONFIG_HOME", xdg.get().asFile.path)
    doFirst { xdg.get().asFile.mkdirs() }
}

val contractDir = rootProject.layout.projectDirectory.dir("contracts/undertaking-custody")

tasks.processResources {
    from(contractDir.file("openapi.yaml")) { into("contract") }
    val serviceVersion = project.version.toString()
    inputs.property("serviceVersion", serviceVersion)
    filesMatching("custody-build.properties") { expand("version" to serviceVersion) }
}

tasks.bootJar {
    archiveBaseName = "undertaking-custody-api"
}

tasks.jar {
    enabled = false
}
