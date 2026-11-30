#!/system/bin/sh
# Magisk 开机自启：智能限充守护
# 电量到 80% 停充，跌回 75% 恢复。
LOG=/data/local/tmp/voicebot/charge_autostart.log
mkdir -p /data/local/tmp/voicebot
sleep 25

# 防止重复启动：先清掉所有旧守护，再只起一个。
# （不能只用 grep 判断——命令行本身含脚本名会误判，导致开机起不来）
for p in $(ps -A -o PID,ARGS | grep '[c]harge_limit.sh' | tr -s ' ' | cut -d' ' -f2); do
  kill -9 "$p" 2>/dev/null
done
sleep 1
nohup sh /data/local/tmp/charge_limit.sh >/dev/null 2>&1 &
echo "$(date '+%m-%d %H:%M:%S') 限充守护已启动 pid=$!" >> "$LOG"
