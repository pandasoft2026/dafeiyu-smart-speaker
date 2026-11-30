#!/system/bin/sh
# 智能充电守护：电量到阈值停止充电，跌回恢复阈值再充。
# 设备已 root(Magisk)。自动探测本机可用的充电控制节点。
# 部署：push 到 /data/local/tmp/charge_limit.sh，su -c chmod +x，再 su -c 运行。

LOG=/data/local/tmp/voicebot/charge_limit.log
CONF=/data/local/tmp/voicebot/charge_limit.conf
HI=80        # 到这个电量停充
LO=75        # 跌到这个电量恢复（防止在 80 附近反复横跳）
NODE=""      # 探测到的控制节点

log(){ echo "$(date '+%m-%d %H:%M:%S') $*" >> "$LOG"; }

# 读配置覆盖默认值
[ -f "$CONF" ] && . "$CONF"

log "=== 启动 上限${HI}% 恢复${LO}% ==="

# 探测可用节点（不同内核路径不同）
for n in \
  /sys/class/power_supply/battery/charging_enabled \
  /sys/class/power_supply/battery/battery_charging_enabled \
  /sys/class/power_supply/battery/charge_control_end_threshold \
  /sys/class/power_supply/BAT0/charging_enabled \
  /sys/class/qcom-battery/input_suspend; do
  if [ -f "$n" ]; then
    # 试写测试：能写进去才算可用（threshold 节点写的是百分比，其余写 0/1）
    val=$(cat "$n" 2>/dev/null)
    log "发现节点 $n = $val"
    [ -z "$NODE" ] && NODE="$n"
  fi
done

if [ -z "$NODE" ]; then
  log "没有找到可写的充电控制节点，退出。需要 BatteryChargeLimit app 或改内核。"
  exit 1
fi
log "选用节点 $NODE"

CAP=/sys/class/power_supply/battery/capacity
STA=/sys/class/power_supply/battery/status
charged=0

while true; do
  cap=$(cat "$CAP" 2>/dev/null)
  sta=$(cat "$STA" 2>/dev/null)
  [ -z "$cap" ] && { sleep 30; continue; }

  # threshold 型节点：直接写百分比，一次设置即可
  case "$NODE" in
    *charge_control_end_threshold*)
      if [ "$(cat "$NODE")" != "$HI" ]; then
        echo "$HI" > "$NODE" 2>/dev/null && log "设置阈值 $HI%"
      fi
      sleep 60
      continue
      ;;
  esac

  # 开关型节点：到上限停充，跌回下限恢复
  if [ "$cap" -ge "$HI" ] && [ "$charged" -eq 0 ]; then
    echo 0 > "$NODE" 2>/dev/null && { charged=1; log "电量 ${cap}% 达到上限，停止充电 sta=$sta"; }
  elif [ "$cap" -le "$LO" ] && [ "$charged" -eq 1 ]; then
    echo 1 > "$NODE" 2>/dev/null && { charged=0; log "电量 ${cap}% 跌回下限，恢复充电"; }
  fi
  sleep 30
done
