# -*- coding: utf-8 -*-
"""测流式端到端：从发出问题到第一条 partial、以及首句 mp3 到手。
在 PC 上跑（adb forward 18899->8899）。"""
import json
import time
import urllib.request

BASE = "http://127.0.0.1:18899"


def post(path, obj, timeout=60):
    req = urllib.request.Request(BASE + path,
                                 data=json.dumps(obj, ensure_ascii=False).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read().decode())


def get(path, timeout=30):
    return json.loads(urllib.request.urlopen(BASE + path, timeout=timeout).read().decode())


# 先清掉历史事件
get("/api/events?wait=0")

q = "用三句话介绍你自己，每句不超过十五个字"
t0 = time.time()
r = post("/api/debug/answer", {"text": q})
dt = time.time() - t0
print("API 返回 %.2fs, ans=%d字" % (dt, len(r.get("answer", ""))))

# 抓事件
ev = get("/api/events?wait=2")
events = ev.get("events", [])
for e in events:
    print("event %-10s idx=%s text=%s" % (
        e.get("type"), e.get("idx", ""), (e.get("text") or e.get("q") or "")[:24]))

partials = [e for e in events if e.get("type") == "partial"]
if partials:
    print("共 %d 条 partial" % len(partials))
    print("第一句:", partials[0].get("text"))
else:
    print("!! 没有 partial 事件")
