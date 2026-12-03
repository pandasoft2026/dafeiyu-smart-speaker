# -*- coding: utf-8 -*-
import json, websocket, urllib.request, time

ws_url = None
with urllib.request.urlopen("http://127.0.0.1:19222/json", timeout=5) as r:
    for p in json.loads(r.read().decode()):
        if p.get("type") == "page":
            ws_url = p["webSocketDebuggerUrl"]
            break

ws = websocket.create_connection(ws_url, timeout=10)
expr = 'api("/api/screen", {action:"auto_off", enabled:true, idle_sec:120}).then(function(d){window._r=JSON.stringify(d)}).catch(function(e){window._r="err:"+e.message})'
ws.send(json.dumps({"id": 1, "method": "Runtime.evaluate", "params": {"expression": expr}}))
ws.recv()
time.sleep(2)
ws.send(json.dumps({"id": 2, "method": "Runtime.evaluate", "params": {"expression": "window._r"}}))
raw = ws.recv()
ws.close()
d = json.loads(raw)
print(d.get("result", {}).get("result", {}).get("value", "no value"))
