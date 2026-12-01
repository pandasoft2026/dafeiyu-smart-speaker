# -*- coding: utf-8 -*-
"""验证行情间隔热更新：改 10 秒 → 确认生效 → 改回 5 秒。"""
import json
import subprocess
import time
import urllib.request

ADB = r"D:\workbuddy\2026-11-19-10-59-25\tools\platform-tools\adb.exe"
HOST = "http://127.0.0.1:18899"
DEVICE = "192.168.137.76:5555"


def ensure_forward():
    for _ in range(6):
        subprocess.run([ADB, "connect", DEVICE], capture_output=True)
        time.sleep(1)
        subprocess.run([ADB, "forward", "tcp:18899", "tcp:8899"], capture_output=True)
        try:
            with urllib.request.urlopen(HOST + "/health", timeout=5) as r:
                if r.read():
                    return True
        except Exception:
            pass
        time.sleep(2)
    return False


def get_cfg():
    with urllib.request.urlopen(HOST + "/api/config", timeout=10) as r:
        return json.loads(r.read().decode())


def save(part):
    req = urllib.request.Request(HOST + "/api/config/save",
                                 data=json.dumps(part).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode())


if not ensure_forward():
    raise SystemExit("设备连接失败")

d = get_cfg()
print("初始 market_ttl =", d["_runtime"]["market_ttl"])

save({"scene": {"market_interval_sec": 10}})
d = get_cfg()
print("改成 10 秒后 market_ttl =", d["_runtime"]["market_ttl"],
      "| scene =", d["scene"]["market_interval_sec"])
assert d["_runtime"]["market_ttl"] == 10.0, "热更新未生效！"

save({"scene": {"market_interval_sec": 5}})
d = get_cfg()
print("改回 5 秒后 market_ttl =", d["_runtime"]["market_ttl"])
assert d["_runtime"]["market_ttl"] == 5.0, "改回失败！"

print("OK: 行情间隔热更新双向验证通过")
