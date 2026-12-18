plugins {
    id("com.android.library")
    id("org.jetbrains.kotlin.plugin.compose")
}

// The whole app: screens, player, feeds, radio, news, books, watch. An app module (app/ here, or a private
// build of your own) adds an Application that extends BrookstreamApp and, optionally, Addons.
android {
    namespace = "app.brookstream"
    compileSdk { version = release(37) { minorApiLevel = 0 } }
    defaultConfig {
        minSdk = 29
        buildConfigField("String", "VERSION_NAME", "\"0.1.0\"")
    }
    buildFeatures {
        compose = true
        buildConfig = true
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}
kotlin { compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) } }

dependencies {
    api("androidx.work:work-runtime-ktx:2.10.5")
    testImplementation("junit:junit:4.13.2")
    api(platform("androidx.compose:compose-bom:2026.09.00"))
    api("androidx.compose.material3:material3")
    api("androidx.compose.foundation:foundation")
    api("androidx.compose.material:material-icons-extended")
    api("androidx.activity:activity-compose:1.13.0")
    api("androidx.lifecycle:lifecycle-runtime-compose:2.11.0")
    api("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.10.2")
    api("androidx.media3:media3-exoplayer:1.11.1")
    api("androidx.media3:media3-session:1.11.1")
    api("androidx.media3:media3-ui:1.11.1")                 // full-screen video
    api("androidx.media3:media3-exoplayer-hls:1.11.1")      // radio stations that stream HLS
    // FFmpeg decoders for what phones' own codecs lack (DTS, TrueHD, AC3/EAC3); version tracks media3.
    api("io.github.anilbeesetti:nextlib-media3ext:1.11.1-0.19.0")
    api("io.coil-kt.coil3:coil-compose:3.6.3")
    api("io.coil-kt.coil3:coil-network-okhttp:3.6.3")
}
