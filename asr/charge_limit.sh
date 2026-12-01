#!/system/bin/sh
# 大肥鱼/京鱼座 i8 Pro 智能限充守护（2026-11-30 实测验证）
# 设备：MT8167S Android 8.1，jd-battery 驱动，已 root(Magisk)
#
# 实测结论：
#   节点 /sys/devices/platform/soc/1100b000.i2c/i2c-2/2-0014/charger_en
#   写 0 -> "Charger Disable", status=Discharging（停充）
#   写 1 -> "Charger enable",  status=Charging（恢复）
#   读 /sys/class/power_supply/battery/capacity 取电量
#
# 策略：电量到 HI(80%) 停充，跌回 LO(75%) 恢复，防止临界反复横跳。
# 配置：/data/local/tmp/voicebot/charge_limit.conf 可覆盖 HI/LO。

LOG=/data/local/tmp/voicebot/charge_limit.log
CONF=/data/local/tmp/voicebot/charge_limit.conf
NODE=/sys/devices/platform/soc/1100b000.i2c/i2c-2/2-0014/charger_en
CAP=/sys/class/power_supply/battery/capacity
STA=/sys/class/power_supply/battery/status
HI=80
LO=75

log(){ echo "$(date '+%m-%d %H:%M:%S') $*" >> "$LOG"; }
read_conf(){
  [ -f "$CONF" ] && . "$CONF"
  # 兜底：配置非法就退回默认
  case "$HI" in ''|*[!0-9]*) HI=80;; esac
  case "$LO" in ''|*[!0-9]*) LO=75;; esac
}
read_conf
log "=== 限充守护启动 上限${HI}% 恢复${LO}% 节点=$(basename $NODE) ==="

[ -f "$NODE" ] || { log "节点不存在 $NODE，退出"; exit 1; }

# 启动时按当前真实状态初始化，避免重启后判断错乱
case "$(cat "$NODE" 2>/dev/null)" in
  *isabl*|*DISABL*|*Disable*) charged=0 ;;   # Charger Disable
  *) charged=1 ;;                             # Charger enable
esac
log "初始充电状态 charged=$charged"
hb=0

while true; do
  read_conf               # 每轮重读，改配置即时生效
  cap=$(cat "$CAP" 2>/dev/null)
  sta=$(cat "$STA" 2>/dev/null)
  [ -z "$cap" ] && { sleep 30; continue; }

  # 心跳：静默期（停充且电量在 LO~HI 之间）什么动作都不做，
  # 没有日志用户会以为守护挂了（2026-12-01 踩过）。每 10 分钟记一次状态。
  hb=$((hb + 1))
  if [ "$hb" -ge 20 ]; then
    hb=0
    log "心跳 电量${cap}% 状态:$sta 充电开关:$([ "$charged" -eq 1 ] && echo 开 || echo 停)"
  fi

  if [ "$cap" -ge "$HI" ] && [ "$charged" -eq 1 ]; then
    echo 0 > "$NODE" 2>/dev/null
    charged=0
    log "电量 ${cap}% >= ${HI}%，停止充电（原状态:$sta）"
  elif [ "$cap" -le "$LO" ] && [ "$charged" -eq 0 ]; then
    echo 1 > "$NODE" 2>/dev/null
    charged=1
    log "电量 ${cap}% <= ${LO}%，恢复充电（原状态:$sta）"
  fi
  sleep 30
done
