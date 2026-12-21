#!/usr/bin/env bash
# Run locally from a reviewed checkout. Only the explicit draft mode contacts GitHub to write.
set -euo pipefail
cd "$(dirname "$0")/.."
case "${1:-}" in build|draft) ;; *) echo "Usage: tools/release.sh build|draft" >&2; exit 2;; esac
test -z "$(git status --porcelain)" || { echo "Commit or set aside changes first" >&2; exit 1; }
commit=$(git rev-parse HEAD)
keys="$HOME/.config/brookstream-signing"
sdk="${ANDROID_HOME:-$HOME/Library/Android/sdk}"
signer="$sdk/build-tools/${BUILD_TOOLS:-36.0.0}/apksigner"
test -x "$signer" && test -r "$keys/release.p12" && test -r "$keys/password" || exit 1
npm test
(cd server && python3 -B -m unittest discover -s tests)
(cd android && ./gradlew :core:testDebugUnitTest :app:releaseLibraries :app:assembleRelease)
apkdir=android/app/build/outputs/apk/release
read -r version code < <(python3 - "$apkdir/output-metadata.json" <<'PY'
import json, re, sys
data = json.load(open(sys.argv[1]))
assert data["applicationId"] == "app.brookstream"
item, = data["elements"]
assert item["outputFile"] == "app-release-unsigned.apk"
assert re.fullmatch(r"\d+\.\d+\.\d+", item["versionName"])
print(item["versionName"], item["versionCode"])
PY
)
tag="v$version"
out=$(mktemp -d "$PWD/android/app/build/release-$tag.XXXXXX")
apk="Brookstream-$version.apk"
deps="dependencies-$version.zip"
python3 tools/sources.py "$out/$deps"
git archive --format=zip --prefix="brookstream-$version/" -o "$out/source-$version.zip" "$commit"
"$signer" sign --ks "$keys/release.p12" --ks-key-alias brookstream --ks-pass "file:$keys/password" \
    --v4-signing-enabled false --out "$out/$apk" "$apkdir/app-release-unsigned.apk"
fingerprint=$("$signer" verify --verbose --print-certs "$out/$apk")
echo "$fingerprint"
digest=$(echo "$fingerprint" | awk '/^Signer #1 certificate SHA-256 digest:/ {print $NF}')
grep -Fqx "$digest" docs/signing-sha256.txt
(cd "$out" && shasum -a 256 "$apk" "$deps" "source-$version.zip" > SHA256SUMS)
echo "$out"
if [[ "$1" == draft ]]; then
    repo=brooksr/brookstream
    test "$(gh api "repos/$repo/commits/main" --jq .sha)" = "$commit"
    test -z "$(git status --porcelain)"
    test "$(git rev-parse HEAD)" = "$commit"
    gh release create "$tag" --repo "$repo" --target "$commit" --draft --title "Brookstream $tag" \
        --notes "Android 10+ · universal APK · version code $code

Install **$apk** or add https://github.com/$repo to Obtainium after publication.
Check SHA256SUMS and the [signing certificate](https://github.com/$repo/blob/$commit/docs/signing-sha256.txt).
A debug install uses a different key. Export subscriptions before uninstalling it. Local data may be lost.

GPLv3. Download source-$version.zip for the app and build scripts, and $deps for library sources.
See [build instructions](https://github.com/$repo/blob/$commit/docs/RELEASING.md).
Personal project, provided as-is with no guaranteed updates or support." \
        "$out/$apk" "$out/$deps" "$out/source-$version.zip" "$out/SHA256SUMS"
fi
