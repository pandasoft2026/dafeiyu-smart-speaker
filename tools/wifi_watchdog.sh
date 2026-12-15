#!/system/bin/sh
# WiFi 看门狗：检测网络僵死（显示已连接但无流量），自动重连
# 12-15 用户要求：热点/WiFi 出问题后音箱自动恢复

trap '' HUP INT TERM  # 忽略挂断信号，父 shell 退出时不被杀
#
# 原理：
#   音箱 WiFi 有时显示"已连接"但实际无流量（ARP 僵死、DHCP 过期）。
#   本脚本每 30 秒 ping 网关，连续 3 次失败就 toggle WiFi（关→开），
#   强制重新关联+获取新 DHCP 租约。
#
# 日志：/data/local/tmp/wifi_watchdog.log

LOG=/data/local/tmp/wifi_watchdog.log
GATEWAY=192.168.137.1   # PC 移动热点网关
FAIL_LIMIT=3            # 连续失败几次触发重连
INTERVAL=30             # 检测间隔（秒）
FAIL_COUNT=0

log() {
    echo "$(date '+%Y-%m-%d %H:%M:%S') $1" >> "$LOG"
}

log "=== WiFi 看门狗启动 (pid=$$) ==="

while true; do
    # ping 网关，2 秒超时
    if ping -c 1 -W 2 "$GATEWAY" >/dev/null 2>&1; then
        if [ "$FAIL_COUNT" -gt 0 ]; then
            log "网络恢复（之前连续失败 ${FAIL_COUNT} 次）"
        fi
        FAIL_COUNT=0
    else
        FAIL_COUNT=$((FAIL_COUNT + 1))
        log "ping 网关失败 (${FAIL_COUNT}/${FAIL_LIMIT})"
        if [ "$FAIL_COUNT" -ge "$FAIL_LIMIT" ]; then
            log "连续 ${FAIL_LIMIT} 次失败，触发 WiFi 重连"
            # 关 WiFi
            svc wifi disable
            log "WiFi 已关闭，等待 3 秒..."
            sleep 3
            # 开 WiFi
            svc wifi enable
            log "WiFi 已重新开启"
            FAIL_COUNT=0
            # 等 10 秒让关联+DCHP 完成
            sleep 10
            # 验证恢复
            if ping -c 1 -W 3 "$GATEWAY" >/dev/null 2>&1; then
                log "重连成功，网络已恢复"
            else
                log "重连后仍不通，下次循环再试"
            fi
        fi
    fi
    sleep "$INTERVAL"
done
