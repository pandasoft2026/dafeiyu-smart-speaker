# -*- coding: utf-8 -*-
import sys,time
sys.path.insert(0,"/data/local/tmp/voicebot")
import edge_tts_lite as E
for v in ["zh-CN-YunjianNeural","zh-CN-YunyangNeural"]:
    t=time.time()
    try:
        d=E.synth("梁圣已上线。",voice=v,pitch=-15,rate=-8,timeout=20)
        print(v,"OK",len(d),"字节 %.2fs"%(time.time()-t))
    except Exception as e:
        print(v,"FAIL",type(e).__name__,str(e)[:60])
