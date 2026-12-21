# Android releases

Brookstream has no release schedule. Commits, tags and CI runs do not publish APKs.

## Build from source

Use the matching source archive or Git commit, JDK 21 and the Android SDK with platform 37.
From `android/` run `./gradlew :core:testDebugUnitTest :app:assembleRelease`.
The universal unsigned APK is in `app/build/outputs/apk/release/`. Sign your own build
with your own key. It cannot update an installation signed by someone else.

Gradle downloads dependencies from Google Maven and Maven Central.
The matching dependencies ZIP contains the resolved version list, Maven source JARs,
NextLib source (including its Gradle, CMake and FFmpeg build scripts), and native
upstream archives. To rebuild NextLib, extract its archive and follow its README
and `ffmpeg/setup.sh` for build prerequisites. Replace the NextLib dependency in
`android/core/build.gradle.kts` with the rebuilt Media3 extension and its dependencies.
These are source distributions, not an offline SDK or a promise of byte-identical builds.

## Prepare a release locally

1. Review changes, dependency licenses and native sources. Update `versionCode`
   and `versionName` in `android/app/build.gradle.kts` and the displayed version in
   `android/core/build.gradle.kts`. Increase the code for every update. If NextLib
   changes, refresh `tools/native-sources.txt` against its tagged setup script and
   check the packaged notices. Never accept a changed archive hash without review.
2. Commit and push the reviewed source to main. Use a clean checkout with Node,
   Python 3.11+, curl, shasum, GitHub CLI, JAVA_HOME and ANDROID_HOME configured.
   Set BUILD_TOOLS if using a version other than 36.0.0.
3. Run `tools/release.sh build` for a local test or `tools/release.sh draft` to
   run the tests, sign locally, verify the certificate, package sources, calculate
   checksums and upload a GitHub **draft**. The script prints the output directory.
4. Check the APK on a device, review the release notes, and check all four assets
   before deciding whether to publish manually. Keep the sources available alongside
   every distributed APK. Obtainium can see published releases only.

The maintainer's PKCS12 key (alias `brookstream`) and password file live outside
Git in `~/.config/brookstream-signing/` as `release.p12` and `password`.
Keep an encrypted offline backup of both. Never upload them or share CI credentials
with the build. Compare the SHA-256 certificate digest from
`apksigner verify --print-certs Brookstream-VERSION.apk` to [the public fingerprint](signing-sha256.txt).
