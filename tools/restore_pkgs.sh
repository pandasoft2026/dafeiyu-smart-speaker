#!/bin/sh
# 设备恢复脚本：adb 一旦回来，先跑这个把「可能有副作用」的包还原
# 用法：bash tools/restore_pkgs.sh [包名...]
# 不带参数则还原全部被禁用的包（含此前测试禁用的）

set -e
ADB="D:/workbuddy/2026-11-19-10-59-25/tools/platform-tools/adb.exe"

PKGS="com.sohu.inputmethod.sogou.tv com.android.gallery3d com.dangbeimarket \
tv.danmaku.bili com.dafeiyu.sherpatest com.android.exchange \
com.android.providers.contacts com.mediatek.camera com.mediatek.mtklogger \
com.mediatek.mtklogger.proxy com.mediatek.engineermode \
com.mediatek.dataprotection com.mediatek.sensorhub.ui com.svox.pico \
com.android.provision com.android.managedprovisioning \
com.android.companiondevicemanager com.android.carrierdefaultapp \
com.android.sharedstoragebackup com.android.storagemanager \
com.android.documentsui com.android.mtp com.android.captiveportallogin \
com.android.bluetoothmidiservice"

if [ $# -gt 0 ]; then
  PKGS="$@"
fi

for p in $PKGS; do
  out=$("$ADB" shell "su -c 'pm enable $p'" 2>&1)
  case "$out" in
    *enabled*|*Enabled*) echo "已还原 $p" ;;
    *) echo "跳过   $p  $out" ;;
  esac
done
