# -*- coding: utf-8 -*-
"""生成唤醒词测试 wav：调设备 TTS 拿 mp3 → PyAV 解码成 16k 单声道 wav。
wav 推到设备后用 tinyplay 从扬声器放出，等价于真人对音箱喊唤醒词。
"""
import io
import subprocess
import sys
import urllib.request
import wave

import av

ADB = r"D:\workbuddy\2026-11-19-10-59-25\tools\platform-tools\adb.exe"
DEV = sys.argv[1] if len(sys.argv) > 1 else "192.168.137.254:5555"
BASE = "http://127.0.0.1:18899"   # 已 adb forward


def make_wav(text, out, voice="zh-CN-XiaoyiNeural", pitch=28, rate=4):
    url = (BASE + "/api/tts?text=" + urllib.request.quote(text)
           + "&voice=" + voice + "&pitch=%d&rate=%d" % (pitch, rate))
    mp3 = urllib.request.urlopen(url, timeout=30).read()
    if not mp3.startswith(b"\xff\xfb") and not mp3.startswith(b"\xff\xf3"):
        print("TTS 返回不是 mp3:", mp3[:20])
        return False
    import numpy as np
    cont = av.open(io.BytesIO(mp3), format="mp3")
    chunks = []
    for frame in cont.decode(audio=0):
        a = frame.to_ndarray()          # PyAV 19: 无 format 参数，shape=(声道, 采样)
        if a.ndim > 1:
            a = a.mean(axis=0)          # 压声道维，保留采样维
        # flt/f32 需转成 int16
        if a.dtype != np.int16:
            a = (np.clip(a, -1.0, 1.0) * 32767).astype(np.int16)
        chunks.append(a)
    if not chunks:
        return False
    pcm = np.concatenate(chunks)
    # 重采样到 16k：TTS 出来一般是 24k
    if frame.sample_rate != 16000:
        n = int(len(pcm) * 16000.0 / frame.sample_rate)
        idx = (np.arange(n) * frame.sample_rate / 16000.0).astype(int)
        pcm = pcm[idx]
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(pcm.tobytes())
    print("%-16s -> %s  %.2fs" % (text, out, len(pcm) / 16000.0))
    return True


if __name__ == "__main__":
    subprocess.run([ADB, "connect", DEV], capture_output=True)
    import time
    time.sleep(1)
    subprocess.run([ADB, "forward", "tcp:18899", "tcp:8899"], capture_output=True)
    tasks = [
        ("肥鱼肥鱼", "wake_fish.wav"),
        ("你好梁圣", "wake_sage.wav"),
        ("肥鱼肥鱼今天天气怎么样", "wake_fish_q.wav"),
    ]
    for text, name in tasks:
        if not make_wav(text, name):
            print("FAIL", text)
            continue
        subprocess.run([ADB, "push", name, "/data/local/tmp/" + name],
                       capture_output=True)
        print("  pushed")
