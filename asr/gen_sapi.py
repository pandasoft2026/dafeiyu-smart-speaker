# -*- coding: utf-8 -*-
"""用 Windows SAPI 生成中文指令 wav（供 PC 喇叭回环测试）。"""
import sys, os
import comtypes.client

ROOT = "D:/workbuddy/2026-11-19-10-59-25"

def gen(text, out):
    engine = comtypes.client.CreateObject("SAPI.SpVoice")
    stream = comtypes.client.CreateObject("SAPI.SpFileStream")
    stream.Open(os.path.join(ROOT, out), 3)  # SSFM_CREATEFORWRITE
    engine.AudioOutputStream = stream
    engine.Speak(text, 0)
    stream.Close()
    print("生成 %s: %s" % (out, text))

for i, t in enumerate(sys.argv[1:]):
    gen(t, "sapi_cmd_%d.wav" % i)
