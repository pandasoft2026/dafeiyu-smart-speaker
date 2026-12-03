# -*- coding: utf-8 -*-
p="/data/local/tmp/voicebot/svc.log"
lines=open(p,encoding="utf-8",errors="replace").read().splitlines()
for i,l in enumerate(lines):
    if "16:23:" in l and i>0:
        print(l[:170])
