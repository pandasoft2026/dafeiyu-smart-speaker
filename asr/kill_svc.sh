#!/system/bin/sh
# 彻底清理语音服务进程（旧进程占着 8899 时新代码起不来）
for p in $(ps -A -o PID,ARGS | grep "service[.]py" | grep -v grep | sed 's/^ *//' | cut -d' ' -f1); do
  kill -9 "$p" 2>/dev/null
done
sleep 2
if ps -A -o ARGS | grep -q "[s]ervice.py"; then
  echo "STILL_ALIVE"
else
  echo "ALL_DEAD"
fi
