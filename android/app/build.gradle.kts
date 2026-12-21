plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.plugin.compose")
}

// The public app: Brookstream's core with no add-ons. Everything is configured inside the app.
android {
    namespace = "app.brookstream.oss"
    compileSdk { version = release(37) { minorApiLevel = 0 } }
    defaultConfig {
        applicationId = "app.brookstream"
        minSdk = 29
        targetSdk = 37
        versionCode = 1
        versionName = "0.1.0"
    }
    buildTypes {
        getByName("release") {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"))
        }
    }
    buildFeatures { compose = true }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}
kotlin { compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) } }

dependencies {
    implementation(project(":core"))
}

// Record the resolved artifacts, including transitive libraries, for the release source archive.
val runtimeArtifacts = providers.provider { configurations.getByName("releaseRuntimeClasspath").incoming.resolutionResult.allComponents }
tasks.register("releaseLibraries") {
    val report = layout.buildDirectory.file("release-libraries.txt")
    doLast {
        report.get().asFile.apply {
            parentFile.mkdirs()
            writeText(runtimeArtifacts.get().filter {
                it.id is org.gradle.api.artifacts.component.ModuleComponentIdentifier
            }.map { it.id.displayName }.distinct().sorted().joinToString("\n", postfix = "\n"))
        }
    }
}
