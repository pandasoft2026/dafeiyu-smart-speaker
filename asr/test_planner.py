# -*- coding: utf-8 -*-
"""planner CRUD + 闹钟时间归一化 + 触发链路测试（自动重连 adb）

静音策略：闹钟到点会推 alarm 事件，前端拿到会播报。脚本用 1.5s 高频轮询
自己消费事件，前端抢不到就不发声；若前端抢到，短促一声属于功能本身在响。
"""
import json
import subprocess
import time
import urllib.request

ADB = r"D:\workbuddy\2026-11-19-10-59-25\tools\platform-tools\adb.exe"
HOST = "http://127.0.0.1:18899"


def adb(*args):
    subprocess.run([ADB] + list(args), capture_output=True, timeout=30)


def ensure_conn():
    for _ in range(5):
        try:
            with urllib.request.urlopen(HOST + "/health", timeout=5) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        adb("connect", "192.168.137.76:5555")
        time.sleep(2)
        adb("forward", "tcp:18899", "tcp:8899")
        time.sleep(1)
    return False


def post(path, data):
    body = json.dumps(data).encode()
    req = urllib.request.Request(HOST + path, data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode())


def get(path, data=None):
    """GET 或 POST（/api/planner/raw 在 do_POST 里，必须 POST）"""
    if data is None:
        with urllib.request.urlopen(HOST + path, timeout=15) as r:
            return json.loads(r.read().decode())
    body = json.dumps(data).encode()
    req = urllib.request.Request(HOST + path, data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode())


if not ensure_conn():
    raise SystemExit("设备连不上，中止")

print("== 1. 创建三类条目 ==")
note = post("/api/planner/save", {"op": "add", "kind": "note",
             "fields": {"text": "测试日志-创建提醒买牛奶", "time": "2026-12-01 15:00"}})
print("note  :", note)
alarm = post("/api/planner/save", {"op": "add", "kind": "alarm",
             "fields": {"time": "2026-12-01 15:30", "text": "测试闹钟-喝水提醒"}})
print("alarm :", alarm)
event = post("/api/planner/save", {"op": "add", "kind": "event",
             "fields": {"time": "2026-12-02 09:00", "text": "测试日程-团队周会"}})
print("event :", event)

print("== 2. 闹钟时间归一化（h/m/day 是否落库） ==")
raw = get("/api/planner/raw", {})
a = [x for x in raw.get("alarms", []) if str(x.get("id")) == str(alarm.get("id"))]
if a:
    it = a[0]
    print("h=%s m=%s day=%s done=%s" % (it.get("h"), it.get("m"),
                                        it.get("day"), it.get("done")))
    assert it.get("h") is not None and it.get("m") is not None and it.get("day") is not None, \
        "归一化失败：闹钟缺 h/m/day，永远不会响"
    print("归一化 OK")
else:
    print("!! 找不到刚建的闹钟")

print("== 3. 拉取三张卡片 ==")
cards = get("/api/planner", {})
print("notes  :", len(cards.get("notes", [])))
print("alarms :", len(cards.get("alarms", [])))
print("events :", len(cards.get("events", [])))

print("== 4. 修改闹钟时间 ==")
upd = post("/api/planner/save", {"op": "update", "kind": "alarm",
           "id": alarm.get("id"), "fields": {"time": "2026-12-01 16:00"}})
print("update:", upd)
raw2 = get("/api/planner/raw", {})
a2 = [x for x in raw2.get("alarms", []) if str(x.get("id")) == str(alarm.get("id"))]
if a2:
    print("改后 h=%s m=%s day=%s" % (a2[0].get("h"), a2[0].get("m"), a2[0].get("day")))
    assert (a2[0].get("h"), a2[0].get("m")) == (16, 0), "改时间归一化失败"
    print("改时间 OK")
else:
    print("!! 找不到闹钟")

print("== 5. 删除条目 ==")
dele = post("/api/planner/save", {"op": "delete", "kind": "note",
             "id": note.get("id")})
print("delete:", dele)
raw3 = get("/api/planner/raw", {})
n3 = [x for x in raw3.get("notes", []) if str(x.get("id")) == str(note.get("id"))]
print("删后还在吗:", bool(n3))
assert not n3, "删除失败"

print("== 6. 触发链路（抢事件验证，不发声） ==")
# 推到下一分钟边界后 10 秒，闹钟必到点；脚本 1.5s 一轮自己消费事件
now = time.localtime()
due_in = 60 - now.tm_sec            # 距下一分钟边界的秒数
fire_at = time.time() + due_in + 10
post("/api/planner/save", {"op": "add", "kind": "alarm",
     "fields": {"time": time.strftime("%Y-%m-%d %H:%M", time.localtime(fire_at)),
                "text": "触发链路测试"}})
print("闹钟设在 %s，等 %d 秒..." % (time.strftime("%H:%M:%S", time.localtime(fire_at)),
                                  fire_at - time.time()))
got = None
while time.time() < fire_at + 25:
    try:
        evs = get("/api/events?wait=0").get("events", [])
        for e in evs:
            if e.get("type") == "alarm":
                got = e
                break
    except Exception:
        pass
    if got:
        break
    time.sleep(1)
print("alarm 事件:", got)
assert got, "闹钟到点没推事件（触发链路失败）"
print("触发链路 OK")
