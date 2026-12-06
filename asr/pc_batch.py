# -*- coding: utf-8 -*-
"""批量 PC 喇叭功能指令测试：播放 wav，等待唤醒链路，提取日志结果。"""
import sys, time, subprocess, os, threading, urllib.request, json
import winsound

ROOT = "D:/workbuddy/2026-11-19-10-59-25"
ADB = ROOT + "/tools/platform-tools/adb.exe"
PEAK = "http://127.0.0.1:18899/api/peak"
LOG = "/data/local/tmp/voicebot/svc.log"

def adb(args, timeout=30):
    r = subprocess.run([ADB] + args, capture_output=True, text=True, timeout=timeout)
    return r.stdout.strip() + r.stderr.strip()

def loglines(n):
    return adb(["shell", "su -c 'tail -%d %s'" % (n, LOG)]).splitlines()

def peak():
    try:
        with urllib.request.urlopen(PEAK, timeout=3) as r:
            return json.loads(r.read().decode()).get("peak", 0)
    except Exception:
        return -1

def play(path):
    samples = []
    stop = [False]
    def sampler():
        while not stop[0]:
            samples.append(peak()); time.sleep(0.1)
    t = threading.Thread(target=sampler); t.start()
    winsound.PlaySound(path, winsound.SND_FILENAME)
    time.sleep(0.3); stop[0] = True; t.join()
    return max(samples) if samples else 0

wavs = sys.argv[1:]
for i, wav in enumerate(wavs):
    path = os.path.join(ROOT, wav)
    if not os.path.exists(path):
        print("跳过（不存在）:", wav); continue
    before = len(loglines(2000))
    mx = play(path)
    print("\n=== [%d] %s (峰值 %d) ===" % (i+1, wav, mx))
    time.sleep(16)
    lines = loglines(40)
    for ln in lines:
        if any(k in ln for k in ("wake 开闸", "kws 命中", "闸关解码", "后置解码",
                                 "event {'type': 'wake'", "event {'type': 'turn'",
                                 "event {'type': 'heard'")):
            print("  ", ln[:150])
