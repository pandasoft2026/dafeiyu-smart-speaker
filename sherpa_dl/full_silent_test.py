# -*- coding: utf-8 -*-
"""大肥鱼音箱 sherpa-onnx 集成后全量静音测试矩阵"""
import urllib.request, urllib.parse, json, struct, time, sys

BASE_SHERPA = "http://192.168.137.76:8898"
BASE_PY = "http://192.168.137.76:8899"
results = []

def test(name, fn, timeout=30):
    t0 = time.time()
    try:
        r = fn()
        dt = time.time() - t0
        results.append(("PASS", name, str(r)[:150], dt))
        print("[PASS] %-30s %.1fs  %s" % (name, dt, str(r)[:100]))
    except Exception as e:
        dt = time.time() - t0
        results.append(("FAIL", name, str(e)[:80], dt))
        print("[FAIL] %-30s %.1fs  %s" % (name, dt, str(e)[:80]))

# === sherpa 原生 ASR 服务 (端口 8898) ===
test("sherpa /health", lambda: urllib.request.urlopen(BASE_SHERPA+"/health", timeout=5).read().decode())

data = open("sherpa_dl/test0.wav","rb").read()
pcm = data[44:]  # 去WAV头
test("sherpa /asr (test wav)", lambda: urllib.request.urlopen(
    urllib.request.Request(BASE_SHERPA+"/asr", data=pcm, headers={"Content-Type":"application/octet-stream"}),
    timeout=30).read().decode())

test("sherpa /vad (test wav)", lambda: urllib.request.urlopen(
    urllib.request.Request(BASE_SHERPA+"/vad", data=pcm, headers={"Content-Type":"application/octet-stream"}),
    timeout=15).read().decode())

# === Python 后端服务 (端口 8899) ===
test("Python /api/tts", lambda: str(len(urllib.request.urlopen(
    BASE_PY+"/api/tts?text="+urllib.parse.quote("测试"), timeout=15).read()))+" bytes")

test("Python /api/route", lambda: urllib.request.urlopen(
    urllib.request.Request(BASE_PY+"/api/route",
        data=json.dumps({"text":"播放音乐"}).encode("utf-8"),
        headers={"Content-Type":"application/json"}),
    timeout=10).read().decode())

test("Python /api/ask", lambda: urllib.request.urlopen(
    urllib.request.Request(BASE_PY+"/api/ask",
        data=json.dumps({"text":"你好"}).encode("utf-8"),
        headers={"Content-Type":"application/json"}),
    timeout=20).read().decode())

test("Python /api/ask (empty text)", lambda: urllib.request.urlopen(
    urllib.request.Request(BASE_PY+"/api/ask",
        data=json.dumps({"text":""}).encode("utf-8"),
        headers={"Content-Type":"application/json"}),
    timeout=10).read().decode())

test("Python /api/peak", lambda: urllib.request.urlopen(
    urllib.request.Request(BASE_PY+"/api/peak",
        data=b"{}",
        headers={"Content-Type":"application/json"}),
    timeout=10).read().decode())

test("Python /api/mode", lambda: urllib.request.urlopen(
    urllib.request.Request(BASE_PY+"/api/mode",
        data=json.dumps({"mode":"fish"}).encode("utf-8"),
        headers={"Content-Type":"application/json"}),
    timeout=10).read().decode())

# === 汇总 ===
print("\n" + "="*60)
p = sum(1 for s,_,_,_ in results if s=="PASS")
f = sum(1 for s,_,_,_ in results if s=="FAIL")
print("通过 %d / 失败 %d / 共 %d" % (p, f, len(results)))
print("="*60)
for s,n,_,dt in results:
    status = "✓" if s=="PASS" else "✗"
    print("  %s %-30s %.1fs" % (status, n, dt))
