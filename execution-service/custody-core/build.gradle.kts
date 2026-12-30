// The custody domain and its Git adapter. No Spring, no servlet types: the Boot BOM is imported for versions only.
plugins {
    `java-library`
}

dependencies {
    implementation(platform(libs.spring.boot.bom))
    implementation(libs.jgit)
    implementation(libs.jackson.databind)
    implementation(libs.snakeyaml)

    testImplementation(platform(libs.spring.boot.bom))
    testImplementation(libs.junit.jupiter)
    testImplementation(libs.assertj.core)
    testRuntimeOnly(libs.junit.platform.launcher)
}
