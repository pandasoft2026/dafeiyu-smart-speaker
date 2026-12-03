#!/system/bin/sh
# Magisk module service.sh - runs on boot (late_start), already backgrounded by Magisk
# Force enable ADB over TCP 5555 reliably

# wait for boot to settle
sleep 20
setprop service.adb.tcp.port 5555
stop adbd
start adbd

# keepalive: re-assert if something resets the port
while true; do
  sleep 60
  p=$(getprop service.adb.tcp.port 2>/dev/null)
  if [ "$p" != "5555" ]; then
    setprop service.adb.tcp.port 5555
    stop adbd
    start adbd
  fi
done
