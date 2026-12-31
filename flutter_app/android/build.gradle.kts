allprojects {
    repositories {
        google()
        mavenCentral()
    }
}

val newBuildDir: Directory =
    rootProject.layout.buildDirectory
        .dir("../../build")
        .get()
rootProject.layout.buildDirectory.value(newBuildDir)

subprojects {
    val newSubprojectBuildDir: Directory = newBuildDir.dir(project.name)
    project.layout.buildDirectory.value(newSubprojectBuildDir)
}
// Workaround for file_picker 11.x skipping org.jetbrains.kotlin.android on AGP 9+
// while Flutter template still sets android.builtInKotlin=false.
subprojects {
    if (project.name == "file_picker") {
        project.pluginManager.withPlugin("com.android.library") {
            if (!project.pluginManager.hasPlugin("org.jetbrains.kotlin.android")) {
                project.pluginManager.apply("org.jetbrains.kotlin.android")
            }
        }
        project.tasks.withType<org.jetbrains.kotlin.gradle.tasks.KotlinCompile>().configureEach {
            compilerOptions {
                jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
            }
        }
    }
}
subprojects {
    project.evaluationDependsOn(":app")
}

tasks.register<Delete>("clean") {
    delete(rootProject.layout.buildDirectory)
}
