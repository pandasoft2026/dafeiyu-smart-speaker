# -*- coding: utf-8 -*-
"""观察设备稳定性 12 分钟：每 30 秒 ping 一次，记录掉线时刻"""
import subprocess, time

IP = "192.168.137.203"
results = []
t0 = time.time()
while time.time() - t0 < 720:
    r = subprocess.run(["ping", "-n", "1", "-w", "2", IP],
                       capture_output=True, timeout=8)
    alive = r.returncode == 0
    results.append((round(time.time() - t0), alive))
    print("%.0fs: %s" % (time.time() - t0, "在线" if alive else "掉线!!"), flush=True)
    if not alive:
        # 掉线后继续观察 60 秒看是否自愈
        time.sleep(30)
        r2 = subprocess.run(["ping", "-n", "1", "-w", "2", IP], capture_output=True, timeout=8)
        print("  30s后: %s" % ("自愈" if r2.returncode == 0 else "仍掉线"), flush=True)
        if r2.returncode == 0:
            break
    time.sleep(25)

drops = [t for t, a in results if not a]
print("\n== 结论 ==")
if not drops:
    print("12 分钟内零掉线：恢复包后设备稳定，精简禁用是掉线元凶的假设成立")
else:
    print("掉线时刻: %s —— 恢复包未能解决，需查 WiFi 驱动/省电" % drops)
