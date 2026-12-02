#!/usr/bin/env bash
set -euo pipefail

source_dir=$(cd "$(dirname "$0")" && pwd)
output_apk=${1:?Usage: build.sh OUTPUT.apk}
sdk=${ANDROID_SDK_ROOT:-${ANDROID_HOME:?Set ANDROID_SDK_ROOT or ANDROID_HOME}}
android_jar="$sdk/platforms/android-35/android.jar"
tools="$sdk/build-tools/35.0.1"
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT

javac --release 17 -classpath "$android_jar" -d "$scratch" "$source_dir/ButtonHoldProbe.java"
"$tools/d8" --min-api 35 --lib "$android_jar" --output "$scratch" \
    "$scratch/com/nshfoundation/baseline/buttonprobe/ButtonHoldProbe.class"
"$tools/aapt2" link --manifest "$source_dir/AndroidManifest.xml" -I "$android_jar" \
    --min-sdk-version 35 --target-sdk-version 35 -o "$scratch/unaligned.apk"
(cd "$scratch" && zip -q unaligned.apk classes.dex)
"$tools/zipalign" -f 4 "$scratch/unaligned.apk" "$scratch/unsigned.apk"
keytool -genkeypair -keystore "$scratch/test.p12" -storepass android -keypass android \
    -alias button-probe -dname "CN=NSH Baseline Test" -keyalg RSA -validity 2
"$tools/apksigner" sign --ks "$scratch/test.p12" --ks-pass pass:android \
    --out "$output_apk" "$scratch/unsigned.apk"
