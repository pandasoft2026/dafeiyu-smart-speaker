#!/bin/sh
# 部署控制中心 + 配置系统到设备。
# 用法：sh deploy_control.sh   （设备需在线）
set -e
cd /d/workbuddy/2026-11-19-10-59-25
ADB="tools/platform-tools/adb.exe"

echo "[1/6] 连接设备"
"$ADB" connect 192.168.137.254:5555

echo "[2/6] 推送后端模块"
"$ADB" push asr/settings.py /data/local/tmp/voicebot/settings.py
"$ADB" push asr/service.py  /data/local/tmp/voicebot/service.py
"$ADB" push asr/planner.py  /data/local/tmp/voicebot/planner.py

echo "[3/6] 推送控制中心页面"
"$ADB" push apk/assets/control_center.html /data/local/tmp/voicebot/control_center.html

echo "[4/6] 打包并推送前端 APK"
sh build_apk.sh >/dev/null 2>&1 || { echo "APK 打包失败"; exit 1; }
"$ADB" push apk/app.apk /data/local/tmp/dfy.apk
"$ADB" shell "su -c 'pm install -r -d /data/local/tmp/dfy.apk'"

echo "[5/6] 重启服务与界面"
"$ADB" shell "su -c 'kill -9 \$(pidof com.dafeiyu.home); PID=\$(ps -A -o PID,ARGS | grep \"[p]ython3 service\" | sed \"s/^ *//\" | cut -d\" \" -f1); [ -n \"\$PID\" ] && kill -9 \$PID'"
sleep 3
"$ADB" shell "su -c 'am start -n com.dafeiyu.home/.MainActivity'"
echo "等待服务启动 45 秒..."
sleep 45

echo "[6/6] 验证"
"$ADB" forward tcp:18899 tcp:8899
curl -s --max-time 8 http://127.0.0.1:18899/health
echo
curl -s --max-time 8 http://127.0.0.1:18899/api/config | head -c 200
echo
echo "PC 浏览器打开：http://127.0.0.1:18899/control"
echo "部署完成"
