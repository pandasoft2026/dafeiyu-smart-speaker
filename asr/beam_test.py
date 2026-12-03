# -*- coding: utf-8 -*-
"""离线对比混音策略对识别的影响（静音，纯计算）。"""
import array,ctypes,json,os,time,wave
BASE="/data/local/tmp/voicebot"
lib=ctypes.CDLL(BASE+"/libvosk_android.so")
lib.vosk_model_new.restype=ctypes.c_void_p; lib.vosk_model_new.argtypes=[ctypes.c_char_p]
lib.vosk_recognizer_new.restype=ctypes.c_void_p; lib.vosk_recognizer_new.argtypes=[ctypes.c_void_p,ctypes.c_float]
lib.vosk_recognizer_reset.argtypes=[ctypes.c_void_p]
lib.vosk_recognizer_accept_waveform.argtypes=[ctypes.c_void_p,ctypes.c_char_p,ctypes.c_int]
lib.vosk_recognizer_final_result.restype=ctypes.c_char_p; lib.vosk_recognizer_final_result.argtypes=[ctypes.c_void_p]
m=lib.vosk_model_new((BASE+"/model").encode())
r=lib.vosk_recognizer_new(m,16000.0)

def rd(p):
    with wave.open(p,"rb") as w:
        a=array.array("h"); a.frombytes(w.readframes(w.getnframes()))
    return a

chs=[rd(BASE+"/k_ch%d.wav"%i) for i in range(4)]
n=min(len(c) for c in chs)
chs=[c[:n] for c in chs]

def mix_avg():
    return array.array("h",[(chs[0][i]+chs[1][i]+chs[2][i]+chs[3][i])>>2 for i in range(n)])
def pick_best():
    rms=[(sum(v*v for v in c[::16])/max(1,len(c[::16])))**0.5 for c in chs]
    b=rms.index(max(rms)); print("  最响通道 ch%d rms=%.0f"%(b,max(rms)))
    return chs[b]
def beam_delay(maxshift=8):
    # GCC近似：穷举时延，找两两相关最大的shift，对齐后相加
    best_shift=[0,0,0,0]
    ref=chs[0]
    for c in range(1,4):
        best=None
        for s in range(-maxshift,maxshift+1):
            acc=0;cnt=0
            for i in range(2000,n-2000,37):
                acc+=ref[i]*chs[c][i+s];cnt+=1
            v=acc/max(cnt,1)
            if best is None or v>best[1]: best=(s,v)
        best_shift[c]=best[0]
    print("  对齐shift",best_shift)
    out=array.array("h",[0])*n
    for i in range(n):
        s=0
        for c in range(4):
            j=i+best_shift[c]
            if 0<=j<n: s+=chs[c][j]
        out[i]=s>>2
    return out

def rec(a):
    lib.vosk_recognizer_reset(r)
    raw=a.tobytes();CH=4000
    for i in range(0,len(raw),CH):
        lib.vosk_recognizer_accept_waveform(r,raw[i:i+CH],min(CH,len(raw)-i))
    d=json.loads(lib.vosk_recognizer_final_result(r).decode())
    return d.get("text","").replace(" ","")

for name,fn in [("平均",mix_avg),("最响通道",pick_best),("波束成形",lambda:beam_delay())]:
    a=fn();t=time.time()
    print("%-10s %.2fs -> %r"%(name,len(a)/16000,rec(a)))
