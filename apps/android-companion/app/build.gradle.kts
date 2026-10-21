plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
    id("com.google.gms.google-services")
}

android {
    namespace = "com.akworld.companion"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.akworld.executivecompanion"
        minSdk = 26
        targetSdk = 36
        versionCode = 9
        versionName = "0.4.4"
    }

    sourceSets.getByName("main").assets.srcDir(layout.buildDirectory.dir("generated/avatarAssets"))

    buildFeatures {
        compose = true
        buildConfig = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    packaging {
        resources.excludes += setOf(
            "META-INF/AL2.0",
            "META-INF/LGPL2.1",
        )
    }

    testOptions {
        unitTests.isReturnDefaultValues = true
    }
}

kotlin {
    compilerOptions {
        jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
    }
}

dependencies {
    val composeBom = platform("androidx.compose:compose-bom:2025.08.01")
    implementation(composeBom)
    androidTestImplementation(composeBom)

    implementation("androidx.core:core-ktx:1.17.0")
    implementation("androidx.activity:activity-compose:1.11.0")
    // Override legacy transitive Fragment for Activity Result permission compatibility.
    implementation("androidx.fragment:fragment:1.8.9")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.9.3")

    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3")
    debugImplementation("androidx.compose.ui:ui-tooling")

    implementation("com.squareup.okhttp3:okhttp:4.12.0")

    val firebaseBom = platform("com.google.firebase:firebase-bom:34.19.0")
    implementation(firebaseBom)
    implementation("com.google.firebase:firebase-messaging")

    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20240303")
}


// Produce the same rigged CC0 renderer used by Windows; never ship a PNG fallback as live presence.
val buildCompanionAvatar by tasks.registering(Exec::class) {
    workingDir(rootProject.projectDir.parentFile.parentFile)
    commandLine("node", "apps/android-companion/scripts/build-avatar.mjs")
    inputs.dir(rootProject.file("avatar"))
    inputs.dir(rootProject.file("../windows-companion/src/renderer"))
    inputs.file(rootProject.file("scripts/build-avatar.mjs"))
    outputs.dir(layout.buildDirectory.dir("generated/avatarAssets"))
}
tasks.named("preBuild").configure { dependsOn(buildCompanionAvatar) }
