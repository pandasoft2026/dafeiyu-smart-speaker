#!/system/bin/sh
# 充电状态诊断（root）
NODE=/sys/devices/platform/soc/1100b000.i2c/i2c-2/2-0014/charger_en
echo "=== charger_en 节点值 ==="
cat "$NODE" 2>&1
echo "=== battery capacity ==="
cat /sys/class/power_supply/battery/capacity 2>&1
echo "=== battery status ==="
cat /sys/class/power_supply/battery/status 2>&1
echo "=== ac_status ==="
cat /sys/devices/platform/soc/1100b000.i2c/i2c-2/2-0014/ac_status 2>&1
echo "=== charge_limit.log 尾部 ==="
tail -4 /data/local/tmp/voicebot/charge_limit.log 2>&1
echo "=== 守护进程 ==="
ps -A -o PID,ARGS | grep "[c]harge_limit"
echo "=== 电压 ==="
cat /sys/class/power_supply/battery/voltage_now 2>&1
