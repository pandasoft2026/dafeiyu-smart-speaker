#!/bin/sh
<<<<<<< HEAD
# 编译大肥鱼桌面 APK（无需 Gradle，aapt + javac + dx + apksigner）
set -e

# 签名口令从环境变量读，不要写死在脚本里
#   export KS_PASS='你自己的口令'
KS_PASS="${KS_PASS:?请先设置 KS_PASS 环境变量}"
=======
# 编译大肥鱼桌面 APK（multidex: 主代码 classes.dex + sherpa类 classes2.dex）
set -e
>>>>>>> 83ddf2c (feat: 流式ASR + Paraformer二次解码 + KWS唤醒词 + 低开销微浮动画)
cd /d/workbuddy/2026-11-19-10-59-25

SDK=sdk_dl
JAVA_HOME="$(pwd)/$SDK/jdk-17.0.2"
BT="$(pwd)/$SDK/bt/android-8.1.0"
ANDROID_JAR="$(pwd)/$SDK/plat/android-8.1.0/android.jar"
export JAVA_HOME
export PATH="$JAVA_HOME/bin:$PATH"

cd apk
rm -rf build gen base.apk app-unsigned.apk app.apk
<<<<<<< HEAD
mkdir -p build/classes gen

echo "[1/5] 打包资源与清单"
"$BT/aapt.exe" package -f -M AndroidManifest.xml -I "$ANDROID_JAR" -A assets -F base.apk

echo "[2/5] 编译 Java"
find src -name "*.java" > build/sources.txt
javac --release 8 -encoding UTF-8 -classpath "$ANDROID_JAR" -d build/classes @build/sources.txt
find build/classes -name "*.class" | head -5

echo "[3/5] 转 dex"
# --min-sdk-version=26：sherpa-onnx Java 绑定（JDK17 javac）会编出
# invokedynamic 字节码，老 dx 默认按 min-sdk=1 拒绝；本设备 Android 8.1
# （API 27）原生支持 indy，必须显式放行，否则 dex 转换必挂。
"$JAVA_HOME/bin/java.exe" -cp "$BT/lib/dx.jar" com.android.dx.command.Main --dex --min-sdk-version=26 --output=build/classes.dex build/classes

echo "[4/5] 合成 APK"
cp base.apk app-unsigned.apk
cd build
"$JAVA_HOME/bin/jar.exe" uf ../app-unsigned.apk classes.dex 2>/dev/null || \
  "$JAVA_HOME/bin/java.exe" -cp "$JAVA_HOME/lib/tools.jar" sun.tools.jar.Main uf ../app-unsigned.apk classes.dex 2>/dev/null || true
cd ..
# 兜底：用 python 把 dex 塞进 apk
"C:/Users/zlw/.workbuddy/binaries/python/envs/default/Scripts/python.exe" - <<'PY'
import zipfile, shutil, os
=======
mkdir -p build/classes_all build/classes_main build/classes_sherpa gen

echo "[1/6] 打包资源与清单"
"$BT/aapt.exe" package -f -M AndroidManifest.xml -I "$ANDROID_JAR" -A assets -F base.apk

echo "[2/6] 编译 Java（全部一起编译）"
find src -name "*.java" > build/sources.txt
javac --release 8 -encoding UTF-8 -classpath "$ANDROID_JAR" -d build/classes_all @build/sources.txt

echo "[3/6] 拆分 class 文件"
# 主代码: com/dafeiyu/**
mkdir -p build/classes_main/com/dafeiyu
(cd build/classes_all && find com/dafeiyu -name "*.class") | while read f; do
  mkdir -p "build/classes_main/$(dirname $f)"
  cp "build/classes_all/$f" "build/classes_main/$f"
done
# sherpa类: com/k2fsa/**
mkdir -p build/classes_sherpa/com
(cd build/classes_all && find com/k2fsa -name "*.class") | while read f; do
  mkdir -p "build/classes_sherpa/$(dirname $f)"
  cp "build/classes_all/$f" "build/classes_sherpa/$f"
done

echo "[4/6] 转 dex（两个）"
"$JAVA_HOME/bin/java.exe" -cp "$BT/lib/dx.jar" com.android.dx.command.Main \
  --dex --min-sdk-version=26 --output=build/classes.dex build/classes_main
"$JAVA_HOME/bin/java.exe" -cp "$BT/lib/dx.jar" com.android.dx.command.Main \
  --dex --min-sdk-version=26 --output=build/classes2.dex build/classes_sherpa

echo "[5/6] 合成 APK（含 .so + classes2.dex）"
cp base.apk app-unsigned.apk
"C:/Users/zlw/.workbuddy/binaries/python/envs/default/Scripts/python.exe" - <<'PY'
import zipfile, shutil, os, glob
>>>>>>> 83ddf2c (feat: 流式ASR + Paraformer二次解码 + KWS唤醒词 + 低开销微浮动画)
src = "app-unsigned.apk"; dst = "app-unsigned2.apk"
with zipfile.ZipFile(src) as zi, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zo:
    for it in zi.infolist():
        if it.filename == "classes.dex": continue
        zo.writestr(it, zi.read(it.filename))
    zo.write("build/classes.dex", "classes.dex")
<<<<<<< HEAD
shutil.move(dst, src)
z = zipfile.ZipFile(src); print("   apk entries:", len(z.namelist()), "dex?", "classes.dex" in z.namelist())
PY

echo "[5/5] 签名"
if [ ! -f dafeiyu.keystore ]; then
  keytool -genkeypair -keystore dafeiyu.keystore -alias dfy -keyalg RSA -keysize 2048 \
    -validity 10000 -storepass "$KS_PASS" -keypass "$KS_PASS" \
    -dname "CN=DaFeiYu, OU=Home, O=DFY, L=Mianyang, ST=Sichuan, C=CN" 2>/dev/null
fi
"$JAVA_HOME/bin/java.exe" -jar "$BT/lib/apksigner.jar" sign --ks dafeiyu.keystore \
  --ks-pass pass:"$KS_PASS" --key-pass pass:"$KS_PASS" --out app.apk app-unsigned.apk
=======
    zo.write("build/classes2.dex", "classes2.dex")
    for so in glob.glob("libs/armeabi-v7a/*.so"):
        zo.write(so, "lib/armeabi-v7a/" + os.path.basename(so), zipfile.ZIP_STORED)
shutil.move(dst, src)
z = zipfile.ZipFile(src)
so_count = sum(1 for n in z.namelist() if n.startswith("lib/"))
print("   apk entries:", len(z.namelist()),
      "dex1?", "classes.dex" in z.namelist(),
      "dex2?", "classes2.dex" in z.namelist(),
      "so?", so_count)
PY

echo "[6/6] 签名"
if [ ! -f dafeiyu.keystore ]; then
  keytool -genkeypair -keystore dafeiyu.keystore -alias dfy -keyalg RSA -keysize 2048 \
    -validity 10000 -storepass dafeiyu123 -keypass dafeiyu123 \
    -dname "CN=DaFeiYu, OU=Home, O=DFY, L=Mianyang, ST=Sichuan, C=CN" 2>/dev/null
fi
"$JAVA_HOME/bin/java.exe" -jar "$BT/lib/apksigner.jar" sign --ks dafeiyu.keystore \
  --ks-pass pass:dafeiyu123 --key-pass pass:dafeiyu123 --out app.apk app-unsigned.apk
>>>>>>> 83ddf2c (feat: 流式ASR + Paraformer二次解码 + KWS唤醒词 + 低开销微浮动画)
"$JAVA_HOME/bin/java.exe" -jar "$BT/lib/apksigner.jar" verify --print-certs app.apk | head -3
ls -l app.apk
