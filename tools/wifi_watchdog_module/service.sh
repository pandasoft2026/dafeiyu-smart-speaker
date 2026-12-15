#!/system/bin/sh
# WiFi 看门狗启动脚本（Magisk service.sh，开机自动运行）
MODDIR=${0%/*}

# 推送脚本到设备可写目录
cp "$MODDIR/wifi_watchdog.sh" /data/local/tmp/wifi_watchdog.sh
chmod 755 /data/local/tmp/wifi_watchdog.sh

# 后台启动看门狗（setsid 模式，与 restart_svc.sh 同款）
setsid sh /data/local/tmp/wifi_watchdog.sh > /data/local/tmp/wifi_wd.log 2>&1 &
