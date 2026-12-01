# -*- coding: utf-8 -*-
"""CDP 调试小工具：向 WebView 页面 evaluate JS（CDP over websocket）。

用法：python tools/cdp_eval.py "表达式"
前置：adb forward tcp:19222 localabstract:webview_devtools_remote_<pid>
"""
import json
import sys
import urllib.request

import websocket

PORT = 19222


def page_target():
    with urllib.request.urlopen("http://127.0.0.1:%d/json" % PORT, timeout=5) as r:
        for p in json.loads(r.read().decode()):
            if p.get("type") == "page":
                return p["webSocketDebuggerUrl"]
    raise SystemExit("no page target")


def main():
    expr = sys.argv[1]
    ws = websocket.create_connection(page_target(), timeout=8)
    ws.send(json.dumps({
        "id": 1, "method": "Runtime.evaluate",
        "params": {"expression": expr, "returnByValue": True},
    }))
    raw = ws.recv()
    ws.close()
    d = json.loads(raw)
    if "result" in d and "result" in d["result"]:
        print(d["result"]["result"].get("value", d["result"]["result"]))
    else:
        print("RAW:", raw[:400])


if __name__ == "__main__":
    main()
