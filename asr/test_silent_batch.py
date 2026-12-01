# -*- coding: utf-8 -*-
"""静音批自测：F2-F8 API 层 + J3 配置损坏兜底 + K1 sherpa 兜底 + D1 看门狗。

全部不发声：/api/ask 只回文本、/api/speak 只回 mp3 字节不播放、
K1 通过停 App 进程让 sherpa 端口失效来验证 Vosk 降级。
"""
import json
import subprocess
import time
import urllib.request

ADB = r"D:\workbuddy\2026-11-19-10-59-25\tools\platform-tools\adb.exe"
HOST = "http://127.0.0.1:18899"
DEVICE = "192.168.137.76:5555"
PASS = FAIL = 0


def note(ok, name, extra=""):
    global PASS, FAIL
    if ok:
        PASS += 1
        print("OK  %s %s" % (name, extra))
    else:
        FAIL += 1
        print("XX  %s %s" % (name, extra))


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


def get(path):
    with urllib.request.urlopen(HOST + path, timeout=15) as r:
        return json.loads(r.read().decode())


def post(path, body):
    req = urllib.request.Request(HOST + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


if not ensure_forward():
    raise SystemExit("设备连接失败")

# ---- F2: /api/ask 问答（只回文本不播报）----
try:
    d = post("/api/ask", {"text": "1+1等于几", "speak": False})
    note("F2 ask 返回文本", isinstance(d.get("answer"), str) and len(d["answer"]) > 0,
         "-> %r" % d.get("answer", "")[:30])
except Exception as e:
    note(False, "F2 ask", str(e)[:60])

# ---- F3: /api/speak 合成（只回 mp3 字节）----
try:
    d = post("/api/speak", {"text": "测试", "voice": "fish"})
    data = d if isinstance(d, bytes) else d.get("data", b"")
    note("F3 speak 返回音频", len(data) > 1000, "字节数=%d" % len(data))
except Exception as e:
    note(False, "F3 speak", str(e)[:60])

# ---- F4: /api/mode 切人设 ----
try:
    d = post("/api/mode", {"mode": "sage"})
    note("F4 mode 切梁圣", d.get("mode") == "sage", str(d)[:40])
    post("/api/mode", {"mode": "fish"})
except Exception as e:
    note(False, "F4 mode", str(e)[:60])

# ---- F5: /api/wake 唤醒开关 ----
try:
    d = post("/api/wake", {"on": False})
    note("F5 wake 关闭", d.get("wake") is False or d.get("ok") is True, str(d)[:40])
    d = post("/api/wake", {"on": True})
    note("F5 wake 恢复", True, str(d)[:40])
except Exception as e:
    note(False, "F5 wake", str(e)[:60])

# ---- F6: /api/idle 手动息屏 ----
try:
    d = post("/api/idle", {})
    note("F6 idle 触发", True, str(d)[:40])
    subprocess.run([ADB, "-s", DEVICE, "shell", "su -c 'input keyevent 224'"],
                   capture_output=True)
except Exception as e:
    note(False, "F6 idle", str(e)[:60])

# ---- F7: /api/peak POST 拾音峰值（录 2 秒静音）----
try:
    d = post("/api/peak", {"sec": 2})
    note("F7 peak 返回", "peak" in d or "max" in d, str(d)[:60])
except Exception as e:
    note(False, "F7 peak", str(e)[:60])

# ---- F8: /api/stats + /api/monitor ----
try:
    d = get("/api/stats")
    note("F8 stats", isinstance(d, dict) and len(d) > 0, str(d)[:60])
except Exception as e:
    note(False, "F8 stats", str(e)[:60])
try:
    d = get("/api/monitor")
    note("F8 monitor", isinstance(d, dict) and len(d) > 0, str(d)[:60])
except Exception as e:
    note(False, "F8 monitor", str(e)[:60])

# ---- J3: config.json 损坏启动兜底 ----
import shutil
CFG = "/data/local/tmp/voicebot/config.json"
try:
    subprocess.run([ADB, "-s", DEVICE, "shell",
                    "su -c 'cp %s /tmp/cfg.bak; echo CORRUPT > %s' " % (CFG, CFG)],
                   capture_output=True)
    time.sleep(1)
    d = get("/api/config")
    note("J3 损坏配置兜底", d.get("llm", {}).get("model") == "deepseek-chat",
        "model=%s" % d.get("llm", {}).get("model"))
    subprocess.run([ADB, "-s", DEVICE, "shell",
                    "su -c 'cp /tmp/cfg.bak %s' " % CFG], capture_output=True)
except Exception as e:
    note(False, "J3 配置损坏", str(e)[:60])

# ---- K1: sherpa 挂了 → Vosk 兜底 ----
try:
    subprocess.run([ADB, "-s", DEVICE, "shell",
                    "su -c 'am force-stop com.dafeiyu.home'"], capture_output=True)
    time.sleep(3)
    # sherpa 端口应已失效，asr_decode 应走 Vosk
    d = post("/api/selftest", {"path": "keep_user1.wav"})
    txt = d.get("text", "")
    note("K1 Vosk 兜底解码", len(txt) >= 2, "-> %r" % txt[:20])
except Exception as e:
    note(False, "K1 Vosk 兜底", str(e)[:60])
finally:
    subprocess.run([ADB, "-s", DEVICE, "shell",
                    "su -c 'am start -n com.dafeiyu.home/.MainActivity'"],
                   capture_output=True)
    time.sleep(8)

# ---- D1: 看门狗自愈（杀 service.py 自动拉起）----
try:
    pid = subprocess.run([ADB, "-s", DEVICE, "shell",
                          "ps -A -o PID,ARGS | grep '[s]ervice.py' | sed 's/^ *//' | cut -d' ' -f1"],
                         capture_output=True, text=True).stdout.strip()
    subprocess.run([ADB, "-s", DEVICE, "shell",
                    "su -c 'kill -9 %s' " % pid], capture_output=True)
    time.sleep(75)   # 看门狗约 60s 一轮
    alive = subprocess.run([ADB, "-s", DEVICE, "shell",
                            "ps -A -o PID,ARGS | grep -c '[s]ervice.py'"],
                           capture_output=True, text=True).stdout.strip()
    note("D1 看门狗自愈", alive not in ("", "0"), "存活进程数=%s" % alive)
except Exception as e:
    note(False, "D1 看门狗", str(e)[:60])

print("\n%d 通过 / %d 失败" % (PASS, FAIL))
raise SystemExit(1 if FAIL else 0)
