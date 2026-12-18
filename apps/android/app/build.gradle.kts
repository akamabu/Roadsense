plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "dev.roadsense.android"
    compileSdk = 35

    defaultConfig {
        applicationId = "dev.roadsense.android"
        minSdk = 26
        targetSdk = 35
        versionCode = 1
        versionName = "0.1.0"

        ndk {
            abiFilters += listOf("arm64-v8a", "x86_64")
        }
    }

    flavorDimensions += "distribution"
    productFlavors {
        create("foss") {
            dimension = "distribution"
            applicationIdSuffix = ".foss"
            versionNameSuffix = "-foss"
        }
        create("huawei") {
            dimension = "distribution"
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    testOptions {
        unitTests.all {
            it.systemProperty(
                "roadsense.ffi.lib",
                rootProject.file("../../target/debug/libroadsense_ffi.so").absolutePath
            )
            it.systemProperty(
                "roadsense.testdata.dir",
                rootProject.file("../../testdata").absolutePath
            )
        }
    }
}

dependencies {
    implementation(project(":wear-bridge"))
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("com.google.android.material:material:1.12.0")

    "huaweiImplementation"("com.huawei.hms:wearengine:5.0.3.304")

    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20240303")
}
