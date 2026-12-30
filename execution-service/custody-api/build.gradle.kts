// The deployable: undertaking-custody-api-<version>.jar (LAUNCH.md). It packages the bundled contract document, which it
// serves, and the identity of the build.
import java.io.IOException
import java.time.Instant
import java.time.temporal.ChronoUnit
import java.util.concurrent.TimeUnit
import org.openkitty.custody.build.BundleContract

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
    testImplementation(libs.snakeyaml)
    testImplementation(libs.json.schema.validator)
    testImplementation(libs.archunit.junit5)
    testRuntimeOnly(libs.junit.platform.launcher)
}

val contractModule = rootProject.layout.projectDirectory.dir("contracts/undertaking-custody")

// One dereferenced document from the contract module: what the jar packages and serves at /api/v1/openapi.yaml.
val bundleContract by tasks.registering(BundleContract::class) {
    group = "build"
    description = "Writes the dereferenced contract document."
    module = contractModule
    bundle = layout.buildDirectory.file("contract/openapi.yaml")
}

/** What git answers in this directory; null when git is not there, fails or this is no checkout. */
fun git(vararg arguments: String): String? =
    try {
        val process = ProcessBuilder(listOf("git") + arguments).directory(projectDir).redirectError(ProcessBuilder.Redirect.DISCARD).start()
        val output = process.inputStream.bufferedReader().readText().trim()
        if (process.waitFor(30, TimeUnit.SECONDS) && process.exitValue() == 0) output else null
    } catch (e: IOException) {
        null
    }

// Build identity (Open Packs DIRECTIVE_055). A value the build cannot establish is `unknown`, never a guess.
val commit = git("rev-parse", "HEAD")?.takeIf { Regex("[0-9a-f]{40}").matches(it) }
val changes = git("status", "--porcelain", "--untracked-files=no")
val commitSha = if (commit == null || changes == null) "unknown" else if (changes.isEmpty()) commit else "$commit-dirty"
// SOURCE_DATE_EPOCH, when set, makes the jar reproducible byte for byte.
val buildDate =
    (providers.environmentVariable("SOURCE_DATE_EPOCH").map { Instant.ofEpochSecond(it.toLong()) }.orNull ?: Instant.now())
        .truncatedTo(ChronoUnit.SECONDS)
        .toString()

tasks.processResources {
    from(bundleContract) { into("contract") }
    val identity = mapOf("version" to project.version.toString(), "commitSha" to commitSha, "buildDate" to buildDate)
    inputs.properties(identity)
    filesMatching("custody-build.properties") { expand(identity) }
}

tasks.test {
    // JGit, as the fixtures use it, saves what it measures of a file system under the user's XDG configuration
    // directory. The tests never write to the real one.
    val xdg = layout.buildDirectory.dir("test-xdg")
    environment("XDG_CONFIG_HOME", xdg.get().asFile.path)
    doFirst { xdg.get().asFile.mkdirs() }
    // The contract module, for the pieces no route reaches (the endpoint file's schema).
    inputs.dir(contractModule).withPathSensitivity(PathSensitivity.RELATIVE)
    systemProperty("custody.contractModule", contractModule.asFile.path)
}

tasks.bootJar {
    archiveBaseName = "undertaking-custody-api"
}

tasks.jar {
    enabled = false
}
