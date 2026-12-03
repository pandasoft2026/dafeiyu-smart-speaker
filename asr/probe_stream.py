# -*- coding: utf-8 -*-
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
