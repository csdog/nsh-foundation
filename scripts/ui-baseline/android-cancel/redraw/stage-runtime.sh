#!/usr/bin/env bash
# Build only the diagnostic Java runtime. The existing probe builds its Rust host.
set -euo pipefail

crate=${1:?Usage: stage-runtime.sh ANDROID_CRATE BASE_RUNTIME_ROOT NEW_RUNTIME_ROOT}
base=${2:?Expected the pinned NSH runtime root}
output=${3:?Expected a fresh runtime output path}
sdk=${ANDROID_SDK_ROOT:-${ANDROID_HOME:?Set ANDROID_SDK_ROOT or ANDROID_HOME}}
here=$(cd "$(dirname "$0")" && pwd)
android_jar="$sdk/platforms/android-35/android.jar"
base_dev=$(realpath "$base/android/dev")
archive_hash=32a5992d9f5c524773b81cd9cb36eab60829f5be58cd5abaebfee69f2cb859f6
package=nsh-platform-android-0.7.0
if [[ $(sha256sum < "$crate") != "$archive_hash  -" ]]; then
    echo 'Expected the published nsh-platform-android 0.7.0 crate.' >&2
    exit 1
fi
test -d "$base_dev/lib"
test -s "$base_dev/classes.dex"
test ! -e "$output"

scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
tar -xzf "$crate" -C "$scratch" --wildcards "$package/java/*"
java="$scratch/$package/java"
git -C "$scratch/$package" apply "$here/nsh-0.7.0-drawer-redraw.patch"
cp "$here/DrawerRedrawProbe.java" "$java/com/longbridge/nsh/"
mapfile -t sources < <(find "$java" -name '*.java' -print | sort)
javac --release 17 -classpath "$android_jar" -d "$scratch/classes" "${sources[@]}"
jar --create --file "$scratch/runtime.jar" -C "$scratch/classes" .
"$sdk/build-tools/35.0.1/d8" --min-api 26 --lib "$android_jar" --output "$scratch" "$scratch/runtime.jar"
test -s "$scratch/classes.dex"

mkdir "$output"
mkdir -p "$output/android/dev"
cp "$scratch/classes.dex" "$output/android/dev/"
ln -s "$base_dev/lib" "$output/android/dev/lib"
