# -*- coding: utf-8 -*-
import urllib.request, json

# Test 30s
req = urllib.request.Request("http://127.0.0.1:8899/api/screen",
    data=json.dumps({"action": "auto_off", "enabled": True, "idle_sec": 30}).encode(),
    headers={"Content-Type": "application/json"})
r = urllib.request.urlopen(req, timeout=5)
print("30s:", r.read().decode())

# Test 120s
req2 = urllib.request.Request("http://127.0.0.1:8899/api/screen",
    data=json.dumps({"action": "auto_off", "enabled": True, "idle_sec": 120}).encode(),
    headers={"Content-Type": "application/json"})
r2 = urllib.request.urlopen(req2, timeout=5)
print("120s:", r2.read().decode())

# Test 300s
req3 = urllib.request.Request("http://127.0.0.1:8899/api/screen",
    data=json.dumps({"action": "auto_off", "enabled": True, "idle_sec": 300}).encode(),
    headers={"Content-Type": "application/json"})
r3 = urllib.request.urlopen(req3, timeout=5)
print("300s:", r3.read().decode())

# Test never (0)
req4 = urllib.request.Request("http://127.0.0.1:8899/api/screen",
    data=json.dumps({"action": "auto_off", "enabled": False, "idle_sec": 0}).encode(),
    headers={"Content-Type": "application/json"})
r4 = urllib.request.urlopen(req4, timeout=5)
print("never:", r4.read().decode())
