# -*- coding: utf-8 -*-
"""PC 喇叭 → 设备麦克风 回环：winsound 播放 + /api/peak 采样。"""
import sys, time, threading, urllib.request, json, os
import winsound

ROOT = "D:/workbuddy/2026-11-19-10-59-25"
URL = "http://127.0.0.1:18899/api/peak"

def peak():
    try:
        with urllib.request.urlopen(URL, timeout=3) as r:
            return json.loads(r.read().decode()).get("peak", 0)
    except Exception:
        return -1

wav = sys.argv[1] if len(sys.argv) > 1 else "test_wake_mono.wav"
path = os.path.join(ROOT, wav)
if not os.path.exists(path):
    print("音频不存在:", path); sys.exit(1)

base = [peak() for _ in range(8)]
time.sleep(0.15)
base = [peak() for _ in range(8)]
print("基线: %s 均值=%.0f" % (base, sum(base)/len(base)))

samples = []
stop = [False]
def sampler():
    while not stop[0]:
        samples.append(peak())
        time.sleep(0.08)

t = threading.Thread(target=sampler); t.start()
winsound.PlaySound(path, winsound.SND_FILENAME)
time.sleep(0.5)
stop[0] = True
t.join()

print("播放期间 %d 点: 最大=%d 均值=%.0f" % (len(samples), max(samples), sum(samples)/len(samples)))
print("逐点:", samples[:60])
