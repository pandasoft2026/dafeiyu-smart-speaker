# -*- coding: utf-8 -*-
import re
p="/data/local/tmp/voicebot/svc.log"
lines=open(p,encoding="utf-8",errors="replace").read().splitlines()
# 找所有 wake 终稿 / event wake / turn，看误触发链
for i,l in enumerate(lines):
    if ("终稿" in l or "event {'type': 'wake'" in l or "turn peak" in l) and i>len(lines)-400:
        print(l[:150])
