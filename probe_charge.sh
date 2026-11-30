#!/bin/sh
# 探测智能充电能力：已装 app + 内核充电控制节点 + 当前电量状态。
# 设备需在线。只读探测，不做任何修改。
ADB="/d/workbuddy/2026-11-19-10-59-25/tools/platform-tools/adb.exe"
# 设备地址从环境变量取，避免硬编码内网 IP 进公开仓库
# 用法：SPEAKER_ADB=<设备IP>:5555 sh probe_charge.sh
DEV=${SPEAKER_ADB:-}
if [ -n "$DEV" ]; then "$ADB" connect "$DEV" >/dev/null 2>&1; fi
sleep 1

echo "=== 1. 已安装的充电/省电相关应用 ==="
"$ADB" shell "su -c 'pm list packages'" 2>/dev/null | grep -iE 'charg|battery|power|batt|节能|充电' || echo "（无匹配）"

echo ""
echo "=== 2. 所有含 charge/battery 的 sysfs 节点 ==="
"$ADB" shell "su -c 'find /sys/class/power_supply /sys/devices -type f 2>/dev/null | grep -iE \"charge|battery|health|capacity\" | head -60'"

echo ""
echo "=== 3. 充电控制关键节点是否存在 ==="
for node in \
  /sys/class/power_supply/battery/charge_control_end_threshold \
  /sys/class/power_supply/battery/charging_enabled \
  /sys/class/power_supply/battery/charge_type \
  /sys/class/power_supply/battery/status \
  /sys/class/power_supply/battery/capacity \
  /sys/class/power_supply/ac/online \
  /sys/class/power_supply/usb/online; do
  echo "--- $node"
  "$ADB" shell "su -c '[ -f $node ] && echo 存在: \$(cat $node) || echo 不存在'"
done

echo ""
echo "=== 4. 电池状态全量 ==="
"$ADB" shell "su -c 'for f in /sys/class/power_supply/battery/*; do echo \"\$(basename \$f)=\$(cat \$f 2>/dev/null)\"; done'" 2>/dev/null | head -40

echo ""
echo "=== 5. 充电动画资源（判断是否厂商定制充电框架）==="
"$ADB" shell "su -c 'ls /system/media/ 2>/dev/null | grep -i charg | head -10'"

echo ""
echo "=== 6. 设置应用里的充电相关 Activity ==="
"$ADB" shell "su -c 'dumpsys package com.android.settings 2>/dev/null | grep -iE \"charg|battery\" | head -20'"
