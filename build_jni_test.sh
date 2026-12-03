#!/bin/sh
set -e
cd /d/workbuddy/2026-11-19-10-59-25
SDK=sdk_dl
JAVA_HOME="$(pwd)/$SDK/jdk-17.0.2"
BT="$(pwd)/$SDK/bt/android-8.1.0"
ANDROID_JAR="$(pwd)/$SDK/plat/android-8.1.0/android.jar"
export JAVA_HOME PATH="$JAVA_HOME/bin:$PATH"
cd jni_test
rm -rf build base.apk app-unsigned.apk test.apk
mkdir -p build/classes
"$BT/aapt.exe" package -f -M AndroidManifest.xml -I "$ANDROID_JAR" -A assets -F base.apk
find src -name "*.java" > build/sources.txt
javac --release 8 -encoding UTF-8 -classpath "$ANDROID_JAR" -d build/classes @build/sources.txt
"$JAVA_HOME/bin/java.exe" -cp "$BT/lib/dx.jar" com.android.dx.command.Main --dex --min-sdk-version=26 --output=build/classes.dex build/classes
cp base.apk app-unsigned.apk
# 用 Python zipfile 塞入 dex 和 so（比 aapt add 可靠）
"C:/Users/zlw/.workbuddy/binaries/python/envs/default/Scripts/python.exe" - <<'PY'
import zipfile
apk="app-unsigned.apk"
with zipfile.ZipFile(apk,"a",zipfile.ZIP_STORED) as z:
    z.write("build/classes.dex","classes.dex")
    import glob,os
    for so in glob.glob("libs/armeabi-v7a/*.so"):
        z.write(so,"lib/armeabi-v7a/"+os.path.basename(so))
print("已塞入 dex + 4个so")
PY
"$JAVA_HOME/bin/java.exe" -jar "$BT/lib/apksigner.jar" sign --ks /d/workbuddy/2026-11-19-10-59-25/apk/dafeiyu.keystore \
  --ks-pass pass:dafeiyu123 --key-pass pass:dafeiyu123 --out test.apk app-unsigned.apk
ls -lh test.apk
