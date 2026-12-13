#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
adb="$ANDROID_HOME/platform-tools/adb"
platform="$ANDROID_HOME/platforms/android-35/android.jar"
tools="$ANDROID_HOME/build-tools/35.0.0"
remote=/data/local/tmp/vc-local-test-$$.jar
trap 'rm -rf "$tmp"; "$adb" shell rm -f "$remote"' EXIT
"$tools/aapt2" compile --dir ../res -o "$tmp/resources.zip"
"$tools/aapt2" link --manifest ../AndroidManifest.xml -I "$platform" --java "$tmp" -o "$tmp/ui.apk" "$tmp/resources.zip"
"$JAVA_HOME/bin/javac" --release 8 -cp "$platform" -d "$tmp" ../src/org/valuecompass/research/*.java "$tmp/org/valuecompass/research/R.java" LocalResearchTest.java
"$tools/d8" --lib "$platform" --min-api 26 --output "$tmp/test.jar" "$tmp"/org/valuecompass/research/*.class
"$adb" push "$tmp/test.jar" "$remote"
"$adb" shell "chmod 444 $remote && CLASSPATH=$remote app_process /system/bin org.valuecompass.research.LocalResearchTest"
