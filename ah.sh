#!/bin/sh
# 统一 adb 入口：保证 daemon 在、保证已连接，再执行命令
# 用法: ./ah.sh <adb-args...>
<<<<<<< HEAD
ADB="/d/workbuddy/2026-11-19-10-59-25/tools/platform-tools/adb.exe"
DEV="${SPEAKER_IP:-192.168.1.50}:5555"
export MSYS_NO_PATHCONV=1

ensure() {
  # daemon 未起就先起
  if ! "$ADB" devices 2>/dev/null | grep -q "$DEV"; then
    "$ADB" connect "$DEV" >/dev/null 2>&1
  fi
  if ! "$ADB" devices 2>/dev/null | grep -q "$DEV"; then
=======
# 设备 IP 会随热点重启变化：优先 $SPEAKER_ADB，否则从已连接设备里挑，
# 都没有就扫已知 IP 列表。
ADB="/d/workbuddy/2026-11-19-10-59-25/tools/platform-tools/adb.exe"
export MSYS_NO_PATHCONV=1

pick_dev() {
  # 1) 环境变量优先
  if [ -n "$SPEAKER_ADB" ]; then
    echo "$SPEAKER_ADB"
    return
  fi
  # 2) 已经连着的设备（排除 emulator）
  d=$("$ADB" devices 2>/dev/null | grep 'device$' | grep -v emulator | head -1 | cut -f1)
  if [ -n "$d" ]; then
    echo "$d"
    return
  fi
  # 3) 已知 IP 列表逐个试
  for ip in 192.168.137.254 192.168.137.74 192.168.1.50; do
    if "$ADB" connect "$ip:5555" 2>/dev/null | grep -q connected; then
      echo "$ip:5555"
      return
    fi
    # connect 可能返回 already connected
    if "$ADB" devices 2>/dev/null | grep -q "$ip:5555"; then
      echo "$ip:5555"
      return
    fi
  done
  echo "192.168.137.254:5555"   # 兜底，让后续报错信息一致
}

DEV=$(pick_dev)
ensure() {
  if ! "$ADB" devices 2>/dev/null | grep -q "$(echo "$DEV" | sed 's/[.[\*^$]/\\&/g')"; then
    "$ADB" connect "$DEV" >/dev/null 2>&1
  fi
  if ! "$ADB" devices 2>/dev/null | grep -q "device$"; then
>>>>>>> 83ddf2c (feat: 流式ASR + Paraformer二次解码 + KWS唤醒词 + 低开销微浮动画)
    sleep 2
    "$ADB" kill-server >/dev/null 2>&1
    "$ADB" start-server >/dev/null 2>&1
    sleep 1
    "$ADB" connect "$DEV" >/dev/null 2>&1
  fi
}

ensure
<<<<<<< HEAD
# 真正执行，失败再确保一次
=======
>>>>>>> 83ddf2c (feat: 流式ASR + Paraformer二次解码 + KWS唤醒词 + 低开销微浮动画)
"$ADB" -s "$DEV" "$@" 2>&1
rc=$?
if [ $rc -ne 0 ]; then
  ensure
  "$ADB" -s "$DEV" "$@"
  rc=$?
fi
exit $rc
