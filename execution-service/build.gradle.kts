// Root project: shared conventions only. Java 25 bytecode (`--release 25`) from a Java 25 toolchain.
// `-Pcustody.javaVersion=<n>` builds with another JDK (25 or later); the bytecode stays Java 25.
// `-Pcustody.version=<version>` names the version of a release build.
plugins {
    alias(libs.plugins.spring.boot) apply false
}

val custodyJavaVersion = providers.gradleProperty("custody.javaVersion").map(String::toInt).orElse(25).get()

// The one place the version is written. A release build names it: `-Pcustody.version=0.1.0`.
val custodyVersion = providers.gradleProperty("custody.version").getOrElse("0.1.0-SNAPSHOT")

allprojects {
    group = "org.open-kitty"
    version = custodyVersion
}

subprojects {
    apply(plugin = "java")

    extensions.configure<JavaPluginExtension> {
        toolchain {
            languageVersion = JavaLanguageVersion.of(custodyJavaVersion)
        }
    }

    tasks.withType<JavaCompile>().configureEach {
        options.encoding = "UTF-8"
        options.release = 25
        options.compilerArgs.addAll(listOf("-parameters", "-Xlint:all,-processing,-serial", "-Werror"))
    }

    tasks.withType<Test>().configureEach {
        useJUnitPlatform()
        testLogging {
            events("failed")
            exceptionFormat = org.gradle.api.tasks.testing.logging.TestExceptionFormat.FULL
        }
    }

    // Reproducible archives: no timestamps, a fixed file order, fixed permissions.
    tasks.withType<AbstractArchiveTask>().configureEach {
        isPreserveFileTimestamps = false
        isReproducibleFileOrder = true
        dirPermissions { unix("755") }
        filePermissions { unix("644") }
    }
}
