#!/usr/bin/env bash
set -euo pipefail
umask 077

module=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
work=${NSH_ANDROID_CALIBRATION_WORK:?private calibration workspace}
sdk=${ANDROID_HOME:?GitHub Android SDK}
case "$work" in "$RUNNER_TEMP"/nsh-android-frame-calibration) ;; *) exit 2 ;; esac
[[ "$GITHUB_ACTIONS" == true && "$RUNNER_ENVIRONMENT" == github-hosted && -c /dev/kvm ]]
[[ ! -e "$work" ]]
(
    cd "$module"
    sha256sum -c support.sha256
)
mkdir -m 700 -- "$work"
mkdir -- "$work/evidence" "$work/wheels" "$work/avd" "$work/cli"

image='system-images;android-35;google_apis;x86_64'
sdkmanager --install 'platforms;android-35' 'build-tools;35.0.1' 'ndk;27.3.13750724' emulator "$image"
ANDROID_AVD_HOME="$work/avd" avdmanager create avd --name nsh-baseline --package "$image" --device pixel_6 <<< no
if [[ ! -r /dev/kvm || ! -w /dev/kvm ]]; then
    sudo -n setfacl -m "u:$(id -u):rw" /dev/kvm
fi
[[ -r /dev/kvm && -w /dev/kvm ]]

release=https://github.com/longbridge/nsh/releases/download/v0.7.0
curl -fsSL --retry 2 --max-time 120 "$release/nsh-linux-x86_64.tar.gz" -o "$work/linux.tar.gz"
curl -fsSL --retry 2 --max-time 120 "$release/nsh-android.tar.gz" -o "$work/android.tar.gz"
(
    cd "$work"
    sha256sum --check <<'SHA'
d281bfa3d93d84e9831e1a97dfdb63104329fcc87a0a48c78db5aeabb00c0073  linux.tar.gz
8503e4d4ee853dfeadf0e5dc984811767da8bc2e9309031870b9309375b754fb  android.tar.gz
SHA
)
tar -xzf "$work/linux.tar.gz" -C "$work/cli"
cli="$work/cli/nsh/bin/nsh"
apksigner="$sdk/build-tools/35.0.1/apksigner"
apksigner_jar="$sdk/build-tools/35.0.1/lib/apksigner.jar"
check_digest() {
    local file=$1 expected=$2
    [[ "$(sha256sum "$file" | cut -d ' ' -f1)" == "$expected" ]]
}
check_digest "$cli" b61339bfc96e6dd2e6c8a684e2dc3f0af619a100a79e9622fe17e9435df89975
check_digest "$apksigner" b47549e373b895ce6ca620d0c7887e674d9615ffa837a86ac601dcfd04adb0f0
check_digest "$apksigner_jar" 00ef9948f843fe395d2440ae3ef41405b8040a6d5d46493bd1902ac0ee6deae7
[[ "$("$cli" --version)" == 'nsh 0.7.0 (3f8ecd8)' ]]

python -m pip --isolated --disable-pip-version-check --no-cache-dir download --index-url https://pypi.org/simple \
    --only-binary=:all: --no-deps --require-hashes --requirement "$module/wheels.txt" --dest "$work/wheels"
python -B "$module/prepare_bindings.py" --wheelhouse "$work/wheels" \
    --proto "$sdk/emulator/lib/emulator_controller.proto" --output "$work/python"
python -B "$module/calibration_runtime.py" stage --official-archive "$work/android.tar.gz" \
    --tagged-dex "$module/tagged-classes.dex" --scratch "$work/trials"
cp -- "$work/trials/stage.json" "$work/python/bindings-proof.json" "$work/evidence/"

# The isolated provisioner refuses an inherited dynamic-loader or ADB override.
# Verify system CPython against the prepared bindings before allocating a guest.
env -u LD_LIBRARY_PATH PYTHONPATH="$work/python/modules:$work/python/bindings" \
    /usr/bin/python3 -sB "$module/prepare_bindings.py" --verify-descriptor "$work/python/modules"
