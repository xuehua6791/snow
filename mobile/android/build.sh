#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
: "${ANDROID_HOME:?Set ANDROID_HOME to your Android SDK directory}"
: "${JAVA_HOME:?Set JAVA_HOME to a JDK installation}"
: "${VC_ANDROID_KEYSTORE:?Set VC_ANDROID_KEYSTORE to the local signing key}"
: "${VC_ANDROID_KEYSTORE_PASSWORD_FILE:?Set VC_ANDROID_KEYSTORE_PASSWORD_FILE to the local password file}"

if [[ $# -ne 2 ]]; then
  printf 'Usage: %s snapshot.json signed-output.apk\n' "$0" >&2
  exit 2
fi

archive=$(realpath "$1")
output=$(realpath -m "$2")
sdk_tools="$ANDROID_HOME/build-tools/35.0.0"
platform="$ANDROID_HOME/platforms/android-35/android.jar"
workspace=$(mktemp -d)
trap 'rm -rf -- "$workspace"' EXIT

test -s "$archive"
test -s "$platform"
test -f "$root/frontend/dist/index.html"
mkdir -p "$workspace/assets/www" "$workspace/res/drawable" "$workspace/classes" "$workspace/dex"
cp -R "$root/frontend/dist/." "$workspace/assets/www/"
cp "$archive" "$workspace/assets/www/snapshot.json"
cp "$root/frontend/public/icon-192.png" "$workspace/res/drawable/launcher.png"
cp -R "$root/mobile/android/res/values" "$workspace/res/"
"$sdk_tools/aapt2" compile --dir "$workspace/res" -o "$workspace/resources.zip"
"$sdk_tools/aapt2" link --manifest "$root/mobile/android/AndroidManifest.xml" -I "$platform" \
  -A "$workspace/assets" -o "$workspace/code-free.apk" "$workspace/resources.zip"

"$JAVA_HOME/bin/javac" --release 8 -cp "$platform" -d "$workspace/classes" \
  "$root/mobile/android/src/org/valuecompass/research/MainActivity.java"
"$JAVA_HOME/bin/jar" cf "$workspace/classes.jar" -C "$workspace/classes" .
"$sdk_tools/d8" --lib "$platform" --min-api 26 --output "$workspace/dex" "$workspace/classes.jar"
python3 - "$workspace" <<'PY'
import sys
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile

root = Path(sys.argv[1])
with ZipFile(root / "code-free.apk", "a", compression=ZIP_STORED) as package:
    package.write(root / "dex/classes.dex", "classes.dex")
PY

"$sdk_tools/zipalign" -f 4 "$workspace/code-free.apk" "$workspace/aligned.apk"
mkdir -p "$(dirname -- "$output")"
"$sdk_tools/apksigner" sign --ks "$VC_ANDROID_KEYSTORE" --ks-key-alias valuecompass \
  --ks-pass "file:$VC_ANDROID_KEYSTORE_PASSWORD_FILE" --out "$output" "$workspace/aligned.apk"
"$sdk_tools/apksigner" verify --verbose "$output"
"$sdk_tools/zipalign" -c 4 "$output"
