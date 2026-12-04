#!/usr/bin/env bash
set -euo pipefail
umask 077

module=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
work=${NSH_ANDROID_CALIBRATION_WORK:?private calibration workspace}
vendor_sdk=${ANDROID_HOME:?GitHub Android SDK}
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
sdkmanager --install 'platforms;android-35' 'ndk;27.3.13750724' emulator "$image"
ANDROID_AVD_HOME="$work/avd" avdmanager create avd --name nsh-baseline --package "$image" --device pixel_6 <<< no
if [[ ! -r /dev/kvm || ! -w /dev/kvm ]]; then
    if command -v setfacl >/dev/null; then
        sudo -n setfacl -m "u:$(id -u):rw" /dev/kvm
    else
        # Use the normal baseline KVM setup in this dedicated GitHub-hosted VM.
        sudo -n chmod a+rw /dev/kvm
    fi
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
check_digest() {
    local file=$1 expected=$2
    [[ "$(sha256sum "$file" | cut -d ' ' -f1)" == "$expected" ]]
}
check_digest "$cli" b61339bfc96e6dd2e6c8a684e2dc3f0af619a100a79e9622fe17e9435df89975

# The stock CLI selects the newest build tools in its SDK. Expose only the
# verified tool package in this private SDK view.
sdk="$work/sdk"
mkdir -p -- "$sdk/build-tools" "$sdk/platforms" "$sdk/ndk" "$sdk/system-images/android-35/google_apis"
ln -s -- "$vendor_sdk/emulator" "$sdk/emulator"
ln -s -- "$vendor_sdk/platforms/android-35" "$sdk/platforms/android-35"
ln -s -- "$vendor_sdk/ndk/27.3.13750724" "$sdk/ndk/27.3.13750724"
ln -s -- "$vendor_sdk/system-images/android-35/google_apis/x86_64" "$sdk/system-images/android-35/google_apis/x86_64"
repository=https://dl.google.com/android/repository
curl -fsSL --retry 2 --max-time 120 "$repository/build-tools_r35.0.1_linux.zip" -o "$work/build-tools.zip"
curl -fsSL --retry 2 --max-time 120 "$repository/platform-tools_r37.0.3-linux.zip" -o "$work/platform-tools.zip"
(
    cd "$work"
    sha1sum --check <<'SHA'
e009a9b188cfeb1d2b4c318ab5cb4f1ddc368861  build-tools.zip
e1579b288a7ae4e9bc28dedec6a154d78b3c04ed  platform-tools.zip
SHA
)
unzip -q "$work/build-tools.zip" -d "$sdk/build-tools"
mv -- "$sdk/build-tools/android-15" "$sdk/build-tools/35.0.1"
unzip -q "$work/platform-tools.zip" -d "$sdk"
check_digest "$sdk/platforms/android-35/android.jar" 4566663c3876e022b4fa4ced8c8697c4ab1688267f090114fd92d027b32e619b
check_digest "$sdk/platform-tools/adb" 7c8042370cb04ad0f6ead179174d8cc52f119ffbcafdefe6db9a4db49b731f95
headless="$sdk/emulator/qemu/linux-x86_64/qemu-system-x86_64-headless"
check_digest "$sdk/emulator/emulator" 5c48296df39c35bad694a361312e3c9915e47d4061eed475b061c98625599173
check_digest "$headless" b7b911bbecea4303624eab82de262550f4d29d389f5f7411de3f586ce0f2f596
apksigner="$sdk/build-tools/35.0.1/apksigner"
apksigner_jar="$sdk/build-tools/35.0.1/lib/apksigner.jar"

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
(
    cd "$sdk"
    sha256sum platform-tools/adb build-tools/35.0.1/apksigner build-tools/35.0.1/lib/apksigner.jar \
        platforms/android-35/android.jar emulator/lib/emulator_controller.proto \
        emulator/emulator emulator/qemu/linux-x86_64/qemu-system-x86_64-headless
) > "$work/evidence/selected-sdk.sha256"

# The isolated provisioner refuses an inherited dynamic-loader or ADB override.
# Verify system CPython against the prepared bindings before allocating a guest.
env -u LD_LIBRARY_PATH PYTHONPATH="$work/python/modules:$work/python/bindings" \
    /usr/bin/python3 -sB "$module/prepare_bindings.py" --verify-descriptor "$work/python/modules"
