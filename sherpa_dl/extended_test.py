# -*- coding: utf-8 -*-
"""扩展静音测试：更多端点 + 异常输入 + 并发 + asr_decode链路"""
import urllib.request, urllib.parse, json, struct, time, threading, sys

SHERPA = "http://192.168.137.76:8898"
PY = "http://192.168.137.76:8899"
results = []

def test(name, fn, timeout=30):
    t0 = time.time()
    try:
        r = fn()
        dt = time.time() - t0
        results.append(("PASS", name, str(r)[:200], dt))
        print("[PASS] %-35s %.1fs  %s" % (name, dt, str(r)[:120]))
    except Exception as e:
        dt = time.time() - t0
        results.append(("FAIL", name, str(e)[:100], dt))
        print("[FAIL] %-35s %.1fs  %s" % (name, dt, str(e)[:100]))

# === sherpa 异常输入 ===
data = open("sherpa_dl/test0.wav","rb").read()
pcm = data[44:]

test("sherpa /asr (empty PCM)", lambda: urllib.request.urlopen(
    urllib.request.Request(SHERPA+"/asr", data=b"", headers={"Content-Type":"application/octet-stream"}),
    timeout=10).read().decode())

test("sherpa /asr (short PCM 100B)", lambda: urllib.request.urlopen(
    urllib.request.Request(SHERPA+"/asr", data=b"\x00"*100, headers={"Content-Type":"application/octet-stream"}),
    timeout=10).read().decode())

test("sherpa /asr (garbage 10KB)", lambda: urllib.request.urlopen(
    urllib.request.Request(SHERPA+"/asr", data=b"\xff"*10240, headers={"Content-Type":"application/octet-stream"}),
    timeout=15).read().decode())

# === sherpa 并发 ===
def concurrent_asr():
    out = []
    def one():
        try:
            r = urllib.request.urlopen(urllib.request.Request(SHERPA+"/asr", data=pcm, headers={"Content-Type":"application/octet-stream"}), timeout=30)
            out.append(r.read().decode())
        except Exception as e:
            out.append(str(e)[:50])
    ts = [threading.Thread(target=one) for _ in range(3)]
    for t in ts: t.start()
    for t in ts: t.join()
    return out

test("sherpa /asr x3 concurrent", lambda: concurrent_asr())

# === Python 更多端点 ===
test("Python /api/speak", lambda: urllib.request.urlopen(
    urllib.request.Request(PY+"/api/speak", data=json.dumps({"text":"你好"}).encode("utf-8"),
        headers={"Content-Type":"application/json"}), timeout=15).read().decode()[:100])

test("Python /api/wake on", lambda: urllib.request.urlopen(
    urllib.request.Request(PY+"/api/wake", data=json.dumps({"active":True}).encode("utf-8"),
        headers={"Content-Type":"application/json"}), timeout=10).read().decode())

test("Python /api/wake off", lambda: urllib.request.urlopen(
    urllib.request.Request(PY+"/api/wake", data=json.dumps({"active":False}).encode("utf-8"),
        headers={"Content-Type":"application/json"}), timeout=10).read().decode())

test("Python /api/activity", lambda: urllib.request.urlopen(
    urllib.request.Request(PY+"/api/activity", data=b"{}",
        headers={"Content-Type":"application/json"}), timeout=10).read().decode())

test("Python /api/idle (set 5s)", lambda: urllib.request.urlopen(
    urllib.request.Request(PY+"/api/idle", data=json.dumps({"sec":5}).encode("utf-8"),
        headers={"Content-Type":"application/json"}), timeout=10).read().decode())

test("Python /api/config/apply", lambda: urllib.request.urlopen(
    urllib.request.Request(PY+"/api/config/apply", data=b"{}",
        headers={"Content-Type":"application/json"}), timeout=10).read().decode())

test("Python /api/tts/voices", lambda: urllib.request.urlopen(PY+"/api/tts/voices", timeout=10).read().decode()[:100])

test("Python /api/events (GET)", lambda: urllib.request.urlopen(PY+"/api/events", timeout=10).read().decode()[:100])

# === asr_decode 链路（/api/listen 用 PCM 模拟） ===
test("Python /api/listen (PCM via sherpa)", lambda: urllib.request.urlopen(
    urllib.request.Request(PY+"/api/listen", data=pcm, headers={"Content-Type":"application/octet-stream"}),
    timeout=30).read().decode()[:200])

# === 汇总 ===
print("\n" + "="*70)
p = sum(1 for s,_,_,_ in results if s=="PASS")
f = sum(1 for s,_,_,_ in results if s=="FAIL")
print("通过 %d / 失败 %d / 共 %d" % (p, f, len(results)))
print("="*70)
for s,n,_,dt in results:
    print("  %s %-35s %.1fs" % ("✓" if s=="PASS" else "✗", n, dt))
