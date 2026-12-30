// Build logic of this repository: the task that writes the dereferenced contract document.
plugins {
    java
}

repositories {
    mavenCentral()
}

dependencies {
    implementation(gradleApi())
    // The version the Spring Boot BOM of gradle/libs.versions.toml manages; buildSrc cannot read that catalog.
    implementation("org.yaml:snakeyaml:2.6")
}

tasks.withType<JavaCompile>().configureEach {
    options.encoding = "UTF-8"
    options.compilerArgs.addAll(listOf("-Xlint:all,-processing,-serial", "-Werror"))
}
