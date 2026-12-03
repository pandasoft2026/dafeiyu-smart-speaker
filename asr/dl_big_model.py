# -*- coding: utf-8 -*-
"""下载并解压 Vosk 大模型 cn-0.22（1.36GB），带断点续传。静默，无声音。"""
import os, time, urllib.request, zipfile
URL="https://alphacephei.com/vosk/models/vosk-model-cn-0.22.zip"
OUT="/data/local/tmp/vosk_big.zip"
TOTAL=1358736686
DEST="/data/local/tmp/voicebot/model_big"
if not os.path.exists(OUT): open(OUT,"wb").close()
have=os.path.getsize(OUT)
print("已有",have,flush=True)
tries=0
while have<TOTAL and tries<200:
    end=min(have+2*1024*1024,TOTAL)-1
    req=urllib.request.Request(URL,headers={"Range":"bytes=%d-%d"%(have,end),"User-Agent":"Mozilla/5.0"})
    try:
        r=urllib.request.urlopen(req,timeout=90); d=r.read(); st=r.status; r.close()
        if st!=206 or len(d)!=(end-have+1):
            tries+=1; time.sleep(1); continue
        with open(OUT,"r+b") as f: f.seek(have); f.write(d)
        have+=len(d)
        if have%(20*1024*1024)<2*1024*1024:
            print("进度 %.0f%%"%(have*100.0/TOTAL),flush=True)
    except Exception as e:
        tries+=1; time.sleep(1)
print("下载完成",have,flush=True)
# 解压
if have==TOTAL:
    os.makedirs(DEST,exist_ok=True)
    with zipfile.ZipFile(OUT) as z:
        for n in z.namelist():
            if n.startswith("vosk-model-cn-0.22/"):
                z.extract(n, DEST)
    print("解压完成",flush=True)
