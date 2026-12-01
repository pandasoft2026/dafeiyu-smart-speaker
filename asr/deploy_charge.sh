#!/system/bin/sh
# 部署新版限充守护（root）
set -e
cd /data/local/tmp

# 1. 杀旧守护
for p in $(ps -A -o PID,ARGS | grep "charge_limit[.]sh" | grep -v grep | sed 's/^ *//' | cut -d' ' -f1); do
  kill -9 "$p" 2>/dev/null
done
sleep 1

# 2. 启动新版（setsid 脱离会话）
setsid sh /data/local/tmp/charge_limit.sh > /dev/null 2>&1 &
sleep 2

# 3. 注册开机自启（service.d 是 Magisk 开机脚本目录）
mkdir -p /data/adb/service.d
cat > /data/adb/service.d/99_charge_limit.sh << 'EOF'
#!/system/bin/sh
setsid sh /data/local/tmp/charge_limit.sh > /dev/null 2>&1 &
EOF
chmod +x /data/adb/service.d/99_charge_limit.sh

# 4. 验证
sleep 2
echo "=== 新守护进程 ==="
ps -A -o PID,ARGS | grep "[c]harge_limit"
echo "=== 节点状态 ==="
cat /sys/devices/platform/soc/1100b000.i2c/i2c-2/2-0014/charger_en
cat /sys/class/power_supply/battery/status
echo "=== 开机自启注册 ==="
ls -la /data/adb/service.d/99_charge_limit.sh
echo "=== 日志 ==="
tail -3 /data/local/tmp/voicebot/charge_limit.log
