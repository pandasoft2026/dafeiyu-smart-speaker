# -*- coding: utf-8 -*-
<<<<<<< HEAD
"""验证 tinycap 是否边录边写（文件实时增长），以决定能否做"说完即停" """
import os, subprocess, time, sys

BASE = "/data/local/tmp/voicebot"
P = BASE + "/probe.wav"


def log(*a):
    print(*a); sys.stdout.flush()


if os.path.exists(P):
    os.remove(P)

proc = subprocess.Popen(["/vendor/bin/tinycap", P, "-D", "0", "-d", "2", "-c", "4",
                         "-r", "16000", "-b", "16", "-T", "5"],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
t0 = time.time()
last = -1
for i in range(22):
    time.sleep(0.25)
    try:
        sz = os.path.getsize(P)
    except Exception:
        sz = -1
    log("%5.2fs size=%d delta=%d" % (time.time() - t0, sz, sz - last if last >= 0 else 0))
    last = sz
proc.wait()
log("done size", os.path.getsize(P))
=======
"""验证 DeepSeek 流式 SSE 在设备上的行为：首 token / 首句到达时间。"""
import json
import os
import time
import urllib.request

KEY = ""
for fp in ("/data/local/tmp/voicebot/api_key.conf",):
    try:
        KEY = open(fp).read().strip().splitlines()[0].strip()
        break
    except Exception:
        pass
if not KEY:
    print("NO_KEY")
    raise SystemExit(1)

q = "用三句话介绍一下你自己，每句不超过十五个字。"
body = json.dumps({
    "model": "deepseek-chat",
    "messages": [
        {"role": "system", "content": "回答简短，两三句话，适合语音播报。"},
        {"role": "user", "content": q},
    ],
    "stream": True,
    "temperature": 0.7,
    "max_tokens": 120,
}).encode()
req = urllib.request.Request(
    "https://api.deepseek.com/chat/completions", data=body,
    headers={"Content-Type": "application/json",
             "Authorization": "Bearer " + KEY})

t0 = time.time()
first_tok = None
first_sent = None
buf = ""
with urllib.request.urlopen(req, timeout=30) as r:
    print("HTTP %d，建连 %.2fs" % (r.status, time.time() - t0))
    for raw in r:
        line = raw.decode("utf-8", "replace").strip()
        if not line.startswith("data:"):
            continue
        payload = line[5:].strip()
        if payload == "[DONE]":
            break
        try:
            d = json.loads(payload)
            delta = d["choices"][0]["delta"].get("content", "")
        except Exception:
            continue
        if not delta:
            continue
        if first_tok is None:
            first_tok = time.time() - t0
            print("首 token: %.2fs  %r" % (first_tok, delta))
        buf += delta
        if first_sent is None:
            for sep in ("。", "！", "？", "\n"):
                i = buf.find(sep)
                if i >= 0:
                    first_sent = time.time() - t0
                    print("首句完成: %.2fs  %r" % (first_sent, buf[:i + 1]))
                    break

print("全文完成: %.2fs  %d 字" % (time.time() - t0, len(buf)))
print("内容:", buf[:120])
>>>>>>> 83ddf2c (feat: 流式ASR + Paraformer二次解码 + KWS唤醒词 + 低开销微浮动画)
