# -*- coding: utf-8 -*-
import urllib.request, json

# /api/listen 自带 STATE["wake"]=False，不需要单独关唤醒
print("Recording... speak now!")
req = urllib.request.Request("http://127.0.0.1:8899/api/listen",
    data=b"{}",
    headers={"Content-Type": "application/json"})
r = urllib.request.urlopen(req, timeout=25)
print("result:", r.read().decode())
