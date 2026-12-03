# -*- coding: utf-8 -*-
"""下载 sherpa-onnx armv7 运行库 + 小中文模型到设备（静默，不播放声音）"""
import os, sys, time, urllib.request
BASE="https://github.com/k2-fsa/sherpa-onnx/releases/download"
LIB="sherpa-onnx-v2.0.3-android-armeabi-v7a-termux-shared.tar.bz2"
MODEL="sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01.tar.bz2"
MIRROR=os.environ.get("GH_MIRROR","https://ghproxy.net/")
def dl(name,tag,out):
    if os.path.exists(out) and os.path.getsize(out)>1000000:
        print("已存在",out,os.path.getsize(out)); return
    url=MIRROR+BASE+"/"+tag+"/"+name
    print("下载",name,"->",out,flush=True)
    req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"})
    with urllib.request.urlopen(req,timeout=120) as r, open(out,"wb") as f:
        while True:
            b=r.read(1024*256)
            if not b: break
            f.write(b)
    print("完成",os.path.getsize(out),flush=True)
if __name__=="__main__":
    what=sys.argv[1] if len(sys.argv)>1 else "lib"
    if what=="lib": dl(LIB,"v2.0.3","/data/local/tmp/sherpa_lib.tar.bz2")
    else: dl(MODEL,"asr-models","/data/local/tmp/sherpa_model2.tar.bz2")
