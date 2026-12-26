set -euo pipefail
out=$PWD/recording/$1
mkdir -p "$out"
work=$(mktemp -d)
cp scripts/ui-baseline/AndroidControl.java "$work"
cd "$work"
sdk="$ANDROID_HOME/platforms/android-35/android.jar"
export PATH="$ANDROID_HOME/build-tools/35.0.1:$PATH"
cat >AndroidManifest.xml <<'XML'
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="org.nshprobe">
<uses-sdk android:minSdkVersion="26" android:targetSdkVersion="35"/>
<application android:theme="@android:style/Theme.Material.Light.NoActionBar" android:hardwareAccelerated="true">
<activity android:name=".AndroidControl" android:exported="true" />
</application></manifest>
XML
javac --release 11 -cp "$sdk" -d . AndroidControl.java
d8 --min-api 26 --lib "$sdk" org/nshprobe/*.class
aapt2 link -I "$sdk" --manifest AndroidManifest.xml -o unsigned.apk
zip -q unsigned.apk classes.dex
zipalign -f 4 unsigned.apk aligned.apk
keytool -genkeypair -keystore key.jks -storepass android -keypass android -alias debug -dname CN=Android -keyalg RSA -validity 1
apksigner sign --ks key.jks --ks-pass pass:android --out demo.apk aligned.apk
adb uninstall org.nshprobe || true
adb install demo.apk
adb logcat -c
adb shell am start -W -n org.nshprobe/.AndroidControl
for i in {1..13}; do
 sleep 2
 adb shell "dumpsys gfxinfo org.nshprobe framestats" >>"$out/native-gfx.txt"
done
adb logcat -d -s NativeProbe:I >"$out/native.txt"
adb shell am force-stop org.nshprobe
