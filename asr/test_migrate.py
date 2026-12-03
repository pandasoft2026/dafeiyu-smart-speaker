# -*- coding: utf-8 -*-
import os
BASE="/data/local/tmp/voicebot"
SCRATCH="/dev"
TTS_DIR=os.path.join(BASE,"tts_cache")
old=os.path.join(SCRATCH,"dfy_tts")
print("old exists",os.path.isdir(old),"new exists",os.path.isdir(TTS_DIR))
names=[n for n in os.listdir(old) if n.endswith(".mp3")]
print("old mp3",len(names))
n=0
for name in names:
    src=os.path.join(old,name);dst=os.path.join(TTS_DIR,name)
    if os.path.exists(dst):continue
    try:
        with open(src,"rb") as fi,open(dst+".tmp","wb") as fo: fo.write(fi.read())
        os.replace(dst+".tmp",dst);os.remove(src);n+=1
    except OSError as e:
        print("fail",name,e);break
print("migrated",n)
print("new now",len([x for x in os.listdir(TTS_DIR) if x.endswith(".mp3")]))
