#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
root=../src/org/valuecompass/research
platform="$ANDROID_HOME/platforms/android-35/android.jar"
tmp=$(mktemp -d)
adb="$ANDROID_HOME/platform-tools/adb"
remote=/data/local/tmp/vc-pick-test-$$.jar
trap 'rm -rf "$tmp"; "$adb" shell rm -f "$remote"' EXIT
"$JAVA_HOME/bin/javac" --release 8 -cp "$platform" -d "$tmp" "$root"/{PickSync,MobileResearch}.java PickSyncTest.java
"$ANDROID_HOME/build-tools/35.0.0/d8" --lib "$platform" --min-api 26 --output "$tmp/test.jar" "$tmp"/org/valuecompass/research/*.class
"$adb" push "$tmp/test.jar" "$remote"
"$adb" shell "chmod 444 $remote && CLASSPATH=$remote app_process /system/bin org.valuecompass.research.PickSyncTest"
