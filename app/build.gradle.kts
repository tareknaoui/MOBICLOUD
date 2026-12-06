/*
 * Copyright 2023 Atick Faisal
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     https://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

@file:Suppress("UnstableApiUsage")

import com.android.build.api.variant.ApplicationAndroidComponentsExtension
import java.io.FileInputStream
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import java.util.Properties

val keystorePropertiesFile: File = rootProject.file("keystore.properties")
val formatter = DateTimeFormatter.ofPattern("yyyy_MM_dd_hh_mm_a")
val currentTime: String = LocalDateTime.now().format(formatter)

val localPropertiesFile: File = rootProject.file("local.properties")
val localProperties = Properties()
if (localPropertiesFile.exists()) {
    localProperties.load(FileInputStream(localPropertiesFile))
}

plugins {
    alias(libs.plugins.jetpack.application)
    alias(libs.plugins.jetpack.dagger.hilt)
    alias(libs.plugins.jetpack.dokka)
    alias(libs.plugins.kotlin.serialization)
    alias(libs.plugins.ksp)
}

android {
    ndkVersion = "26.1.10909125"

    // ... Application Version ...
    val majorUpdateVersion = 1
    val minorUpdateVersion = 2
    val patchVersion = 7

    val mVersionCode = majorUpdateVersion.times(10_000)
        .plus(minorUpdateVersion.times(100))
        .plus(patchVersion)

    val mVersionName = "$majorUpdateVersion.$minorUpdateVersion.$patchVersion"

    defaultConfig {
        versionCode = mVersionCode
        versionName = mVersionName
        applicationId = "com.mobicloud"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        buildConfigField("String", "SUPABASE_URL", "\"${localProperties.getProperty("SUPABASE_URL", "")}\"")
        buildConfigField("String", "SUPABASE_ANON_KEY", "\"${localProperties.getProperty("SUPABASE_ANON_KEY", "")}\"")
        // Fan-out φ du gossip (nombre de voisins par cycle) : -PgossipFanOut=N ou GOSSIP_FAN_OUT
        // dans local.properties ; 2 par défaut (choix énergétique, cf. évaluation).
        val gossipFanOut = ((project.findProperty("gossipFanOut") as String?)
            ?: localProperties.getProperty("GOSSIP_FAN_OUT", "2")).trim().toInt()
        require(gossipFanOut in 1..16) { "gossipFanOut doit être dans 1..16, reçu $gossipFanOut" }
        buildConfigField("int", "GOSSIP_FAN_OUT", gossipFanOut.toString())


        externalNativeBuild {
            cmake {
                cppFlags += "-std=c++17"
            }
        }
        ndk {
            abiFilters += listOf("armeabi-v7a", "arm64-v8a", "x86_64", "x86")
        }
    }

    externalNativeBuild {
        cmake {
            path("src/main/cpp/CMakeLists.txt")
            version = "3.22.1"
        }
    }

    signingConfigs {
        create("release") {
            if (keystorePropertiesFile.exists()) {
                val keystoreProperties = Properties()
                keystoreProperties.load(FileInputStream(keystorePropertiesFile))
                keyAlias = keystoreProperties["keyAlias"] as String
                keyPassword = keystoreProperties["keyPassword"] as String
                storeFile = file(keystoreProperties["storeFile"] as String)
                storePassword = keystoreProperties["storePassword"] as String
            }
        }
    }

    buildTypes {
        debug {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName("debug")
        }
        release {
            isMinifyEnabled = true
            signingConfig = if (keystorePropertiesFile.exists()) {
                signingConfigs.getByName("release")
            } else {
                println(
                    "keystore.properties file not found. Using debug key. Read more here: " +
                            "https://atick.dev/Jetpack-Android-Starter/github",
                )
                signingConfigs.getByName("debug")

            }
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro",
            )
        }
    }

    buildFeatures {
        buildConfig = true
    }

    androidResources {
        generateLocaleConfig = true
    }

    // JVM unit tests : retourner les valeurs par défaut au lieu de lever RuntimeException
    // sur les méthodes du framework Android non mockées (android.util.Log, TextUtils, etc.).
    testOptions {
        unitTests.isReturnDefaultValues = true
        unitTests.all {
            it.maxHeapSize = "4g"
            it.jvmArgs("-XX:+UseG1GC", "-XX:MaxMetaspaceSize=512m")
            it.forkEvery = 20
        }
    }

    namespace = "com.mobicloud.compose"
}

// TODO: AGP 9 Migration - Custom Output Filename
// FIXME: Implement proper AGP 9 approach for custom APK naming
// Previous behavior: Jetpack_release_v{version}_{timestamp}.apk
// Current: Using default AGP naming scheme
//
// AGP 9 removed direct outputFile manipulation. Recommended approaches:
// 1. Use variant.artifacts.use() with SingleArtifact.APK
// 2. Customize via tasks.named<PackageApplication>("package{Variant}")
//
// References:
// - https://github.com/android/gradle-recipes (variantOutput recipe)
// - https://developer.android.com/build/extend-agp
// Tracking: GitHub Issue #579
androidComponents {
    onVariants { variant ->
        // Placeholder for future custom filename logic
        variant.outputs.forEach { output ->
            output.versionName.set("${variant.outputs.first().versionName.getOrElse("1.0.0")}")
        }
    }
}

ksp {
    arg("room.schemaLocation", "$projectDir/schemas")
}

dependencies {
    // ... Core
    implementation(project(":core:ui"))
    implementation(project(":core:network"))
    implementation(project(":core:preferences"))

    // ... Features
    implementation(project(":feature:auth"))
    implementation(project(":feature:home"))
    implementation(project(":feature:profile"))
    implementation(project(":feature:settings"))

    // ... Serialization
    implementation(libs.kotlinx.serialization.protobuf)
    // Optional but sometimes needed internally by serializers
    implementation(libs.kotlinx.serialization.json)

    // ... Security
    implementation(libs.androidx.security.crypto)

    // ... Invitation (QR) — génération uniquement, pas de scan interne (cf. AndroidManifest
    // intent-filter BROWSABLE : l'appareil photo natif route directement vers l'app)
    implementation(libs.zxing.core)

    // ... Sync
    implementation(project(":sync"))

    // ... Splash Screen
    implementation(libs.androidx.core.splashscreen)

    // ... OSS Licenses
    implementation(libs.google.oss.licenses)

    // ... Room
    implementation(libs.room.ktx)
    implementation(libs.room.runtime)
    ksp(libs.room.compiler)

    // Firebase deps retirees en V5 (pivot Zero-Firebase 2026-05-09 — signaling + transport
    // unifies via Serveurs Relais HA WebSocket). Le google-services.json reste pour OAuth.

    // ... LeakCanary
    // Désactivé — ServiceWatcher cause uid=-1 sur Android 12+ (binder UID lost in reflection proxy)
    // debugImplementation(libs.leakcanary.android)

    // ... Testing
    testImplementation(libs.junit)
    testImplementation("io.mockk:mockk:1.13.8")
    // org.json réel en test JVM (le jar Android n'en fournit qu'un stub) : sérialisation relais.
    testImplementation("org.json:json:20231013")
    testImplementation(libs.kotlinx.coroutines.test)
    testImplementation(libs.okhttp.mockwebserver)
    androidTestImplementation(libs.androidx.test.ext)
    androidTestImplementation(libs.androidx.test.runner)
}
