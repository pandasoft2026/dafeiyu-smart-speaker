# -*- coding: utf-8 -*-
"""对比小模型 vs 大模型 Vosk 的加载时间/内存/识别结果（静音，不外放）。"""
import ctypes
import json
import os
import time

BASE = "/data/local/tmp/voicebot"
LIB = BASE + "/libvosk_android.so"
SMALL = BASE + "/model"
BIG = BASE + "/model_big/vosk-model-cn-0.22"
SR = 16000

lib = ctypes.CDLL(LIB)
lib.vosk_model_new.restype = ctypes.c_void_p
lib.vosk_model_new.argtypes = [ctypes.c_char_p]
lib.vosk_model_free.argtypes = [ctypes.c_void_p]
lib.vosk_recognizer_new.restype = ctypes.c_void_p
lib.vosk_recognizer_new.argtypes = [ctypes.c_void_p, ctypes.c_float]
lib.vosk_recognizer_free.argtypes = [ctypes.c_void_p]
lib.vosk_recognizer_reset.argtypes = [ctypes.c_void_p]
lib.vosk_recognizer_accept_waveform.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
lib.vosk_recognizer_final_result.restype = ctypes.c_char_p
lib.vosk_recognizer_final_result.argtypes = [ctypes.c_void_p]


def mem():
    try:
        for line in open("/proc/self/status"):
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) // 1024
    except Exception:
        pass
    return 0


def test_model(path, wavs):
    t0 = time.time()
    m = lib.vosk_model_new(path.encode())
    load = time.time() - t0
    if not m:
        print("  LOAD FAIL", path, flush=True)
        return
    print("  加载 %.2fs  内存 %dMB" % (load, mem()), flush=True)
    r = lib.vosk_recognizer_new(m, float(SR))
    for wav in wavs:
        if not os.path.exists(wav):
            print("  缺文件", wav, flush=True)
            continue
        import wave, array
        with wave.open(wav, "rb") as w:
            a = array.array("h")
            a.frombytes(w.readframes(w.getnframes()))
        t1 = time.time()
        CH = 4000
        raw = a.tobytes()
        for i in range(0, len(raw), CH):
            lib.vosk_recognizer_accept_waveform(r, raw[i:i + CH], min(CH, len(raw) - i))
        res = json.loads(lib.vosk_recognizer_final_result(r).decode())
        dt = time.time() - t1
        print("  %-18s %.2fs -> %r" % (os.path.basename(wav), dt, res.get("text", "")), flush=True)
        lib.vosk_recognizer_reset(r)
    lib.vosk_recognizer_free(r)
    lib.vosk_model_free(m)
    print("  释放后内存 %dMB" % mem(), flush=True)


wavs = [BASE + "/keep_user1.wav", BASE + "/turn_last.wav"]
print("=== 小模型（当前）===", flush=True)
test_model(SMALL, wavs)
print("=== 大模型 cn-0.22（裁剪核心）===", flush=True)
test_model(BIG, wavs)
