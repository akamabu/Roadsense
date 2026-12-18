pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}

dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
        maven {
            url = uri("https://developer.huawei.com/repo/")
        }
    }
}

rootProject.name = "RoadSenseAndroid"
include(":app", ":wear-bridge")
project(":wear-bridge").projectDir = file("../android-wear-bridge")
