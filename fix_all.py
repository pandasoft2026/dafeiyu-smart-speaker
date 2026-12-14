# -*- coding: utf-8 -*-
"""抓住设备在线窗口，一次性完成：掉线诊断 + adbfix 加固 + WiFi 稳定 + 输入法"""
import subprocess, time, sys, json

ADB = r"./tools/platform-tools/adb.exe"
DEV = "192.168.137.203:5555"

def sh(cmd, timeout=25):
    r = subprocess.run([ADB, "-s", DEV, "shell", "su -c " + repr(cmd)],
                       capture_output=True, timeout=timeout)
    return r.stdout.decode("utf-8", "replace").strip()

def connect():
    subprocess.run([ADB, "connect", DEV], capture_output=True, timeout=12)
    r = subprocess.run([ADB, "-s", DEV, "get-state"], capture_output=True, timeout=8)
    return r.stdout.decode().strip() == "device"

print("== 等待在线窗口（最多5分钟，ping 先探路）==")
ok = False
for i in range(60):
    ping = subprocess.run(["ping", "-n", "1", "-w", "2", "192.168.137.203"],
                         capture_output=True, timeout=8)
    if ping.returncode == 0 and connect():
        print("第%d次尝试：在线" % (i + 1))
        ok = True
        break
    time.sleep(5)
if not ok:
    print("未等到窗口，退出")
    sys.exit(1)

print("\n== 1. 掉线诊断 ==")
print("开机时长:", sh("cat /proc/uptime").split()[0], "秒")
print("上次关机原因:", sh("getprop sys.boot.reason"))
print("Magisk 模块列表:", sh("ls /data/adb/modules/"))
print("adbd 进程:", sh("ps -A -o PID,ETIME,ARGS | grep adbd | grep -v grep") or "无")
print("adb 属性:", sh("getprop service.adb.tcp.port; getprop persist.adb.tcp.port"))

print("\n== 2. WiFi 稳定性 ==")
print("stay_on_while_plugged:", sh("settings get global stay_on_while_plugged_in"))
# 插电时保持 WiFi/屏幕不休眠
sh("settings put global stay_on_while_plugged_in 3")
# wlan 省电参数（可写则关）
for p in ["/sys/module/wlan/parameters/wlan_ps_mode",
          "/sys/module/wlan/parameters/wlan_ps_level"]:
    r = sh("echo 0 > " + p)
print("已设置 stay_on_while_plugged_in=3（插电不休眠）")

print("\n== 3. adbfix 模块加固 ==")
mod = "/data/adb/modules/adbfix"
pf = """#!/system/bin/sh
setprop persist.adb.tcp.port 5555
setprop service.adb.tcp.port 5555
stop adbd
start adbd
"""
sv = """#!/system/bin/sh
while true; do
  sleep 15
  if ! pgrep -f adbd >/dev/null; then
    setprop service.adb.tcp.port 5555
    stop adbd
    start adbd
  fi
done
"""
sh("echo '" + pf.replace("'", "'\\''") + "' > " + mod + "/post-fs-data.sh")
sh("echo '" + sv.replace("'", "'\\''") + "' > " + mod + "/service.sh")
sh("chmod 755 " + mod + "/post-fs-data.sh " + mod + "/service.sh")
print("post-fs-data：开机即刻开端口；service：15秒保活（进程死了就重启 adbd）")
print("验证 post-fs-data:", sh("cat " + mod + "/post-fs-data.sh").replace("\n", " | ")[:80])

print("\n== 4. listening 高置信推送（噪声开闸不闪红）==")
subprocess.run([ADB, "-s", DEV, "push", "asr/service.py",
               "/data/local/tmp/voicebot/service.py"], capture_output=True, timeout=30)
sh("sh /data/local/tmp/voicebot/restart_svc.sh")
print("service.py 已推送并重启（listening 仅 pk>=1200 才推）")

print("\n== 5. 输入法 ==")
r = subprocess.run([ADB, "-s", DEV, "install", "-r", "simple-keyboard.apk"],
                   capture_output=True, timeout=90)
print("安装输出:", r.stdout.decode()[-80:])
print("当前 IME:", sh("ime list -s"))
sh("ime enable rkr.simplekeyboard.inputmethod/.SimpleKeyboardInputService")
sh("ime set rkr.simplekeyboard.inputmethod/.SimpleKeyboardInputService")
print("已启用 Simple Keyboard 为默认输入法")
print("\n全部完成")
