#!/system/bin/sh
# adbx.sh —— 设备操作统一封装：自动重连 + 端口转发 + 操作重试
#
# 用法（每次 Bash 调用内完成 connect→forward→操作 全流程）：
#   sh tools/adbx.sh conn                    # 只连接+转发（验证用）
#   sh tools/adbx.sh sh "shell 命令"          # 在设备上执行命令
#   sh tools/adbx.sh push <本地> <设备路径>    # 推送文件
#   sh tools/adbx.sh shot <本地png>           # 截图（exec-out 管道）
#   sh tools/adbx.sh pull <设备路径> <本地>    # 拉文件（exec-out 管道）
#
# 背景：沙箱每次 Bash 调用结束会杀 adb daemon，设备连接随之丢失；
# 本脚本把"重连+转发+操作"打包在一次调用内完成，避免半截连接。
# Git Bash 下推 /data 路径需 MSYS_NO_PATHCONV=1（脚本内部已处理）。

ADB="D:/workbuddy/2026-11-19-10-59-25/tools/platform-tools/adb.exe"
DEVICE="192.168.137.76:5555"
export MSYS_NO_PATHCONV=1

CONNECT_RETRY=8
OP_RETRY=3

connect_once() {
    "$ADB" connect "$DEVICE" >/dev/null 2>&1
    sleep 1
    "$ADB" -s "$DEVICE" get-state 2>/dev/null | grep -q device
}

# IP 漂移兜底：主地址连不上时，扫一遍 /24 的 5555 端口找设备
discover_device() {
    echo "WARN: 主地址 $DEVICE 连不上，扫描网段找设备…" >&2
    rm -f /tmp/adbx_cand
    # 并发探测 192.168.137.0/24:5555，命中写进候选文件
    for off in $(seq 1 254); do
        (echo > /dev/tcp/192.168.137.$off/5555) 2>/dev/null && echo "192.168.137.$off" >> /tmp/adbx_cand &
        # 每 24 个等一轮，别开太多并发
        if [ $((off % 24)) -eq 0 ]; then wait; fi
    done
    wait
    [ -s /tmp/adbx_cand ] || return 1
    while read -r cand; do
        "$ADB" connect "$cand:5555" >/dev/null 2>&1
        sleep 1
        if "$ADB" -s "$cand:5555" get-state 2>/dev/null | grep -q device; then
            DEVICE="$cand:5555"
            echo "发现设备: $DEVICE" >&2
            return 0
        fi
    done < /tmp/adbx_cand
    return 1
}

connect() {
    i=0
    while [ $i -lt $CONNECT_RETRY ]; do
        connect_once && return 0
        i=$((i+1))
        sleep 2
    done
    discover_device && i=0
    while [ $i -lt $CONNECT_RETRY ]; do
        connect_once && return 0
        i=$((i+1))
        sleep 2
    done
    echo "ERR: 设备连接失败（试了 $CONNECT_RETRY 次，网段扫描也失败）" >&2
    return 1
}

forward_ports() {
    "$ADB" -s "$DEVICE" forward tcp:18899 tcp:8899 >/dev/null 2>&1
    "$ADB" -s "$DEVICE" forward tcp:18898 tcp:8898 >/dev/null 2>&1
}

op_with_retry() {
    i=0
    while [ $i -lt $OP_RETRY ]; do
        if "$@"; then return 0; fi
        i=$((i+1))
        sleep 2
        connect_once >/dev/null 2>&1 || true   # 只快速重连一次，不搞 8 次长重试
    done
    return 1
}

main() {
    [ $# -lt 1 ] && { echo "usage: adbx.sh <conn|sh|push|shot|pull> ..."; exit 1; }
    connect || exit 1
    forward_ports

    case "$1" in
        conn)
            echo "OK: 已连接 $DEVICE，端口已转发"
            ;;
        sh)
            shift
            op_with_retry "$ADB" -s "$DEVICE" shell "$@"
            ;;
        push)
            [ $# -lt 3 ] && { echo "usage: adbx.sh push <local> <remote>"; exit 1; }
            op_with_retry "$ADB" -s "$DEVICE" push "$2" "$3"
            ;;
        shot)
            [ $# -lt 2 ] && { echo "usage: adbx.sh shot <local.png>"; exit 1; }
            "$ADB" -s "$DEVICE" exec-out screencap -p > "$2" && echo "OK: 截图 $2" || echo "ERR: 截图失败"
            ;;
        pull)
            [ $# -lt 3 ] && { echo "usage: adbx.sh pull <remote> <local>"; exit 1; }
            op_with_retry "$ADB" -s "$DEVICE" exec-out cat "$2" > "$3" && echo "OK: 已拉取 $3" || echo "ERR: 拉取失败"
            ;;
        *)
            echo "unknown op: $1"; exit 1
            ;;
    esac
}

main "$@"
