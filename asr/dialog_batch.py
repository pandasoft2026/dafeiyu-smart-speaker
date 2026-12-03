# -*- coding: utf-8 -*-
"""批量对话测试：PC TTS 合成 -> 推设备 -> decode_file 识别 -> /api/ask 回答。
绕过 PC 外放的电平问题（实测 PC 语音拾音只有 500，达不到唤醒门限），
直接验证「识别 + 回答」链路质量。静音，不外放。
"""
import io
import json
import subprocess
import sys
import time
import urllib.request
import wave

import av
import numpy as np

ADB = r"D:\workbuddy\2026-11-19-10-59-25\tools\platform-tools\adb.exe"
BASE = "http://127.0.0.1:18899"

CASES = [
    ("天气", "今天天气怎么样"),
    ("时间", "现在几点了"),
    ("日期", "今天星期几"),
    ("自我介绍", "你是谁"),
    ("笑话", "讲个笑话"),
    ("数学", "一百二十三加四百五十六等于多少"),
    ("知识", "光的速度是多少"),
    ("中文常识", "中国首都是哪里"),
    ("闲聊", "你好吗"),
    ("无意义", "啊啊啊"),
    ("长句", "请告诉我今天成都的天气和现在的温度"),
    ("同音", "今天天气怎么样"),
]


def adb(args):
    r = subprocess.run([ADB] + args, capture_output=True, text=True)
    return r.stdout.strip() + r.stderr.strip()


def tts(text, voice="zh-CN-YunxiNeural", pitch=0, rate=-6):
    u = BASE + "/api/tts?text=" + urllib.request.quote(text)
    u += "&voice=" + voice + "&pitch=%d&rate=%d" % (pitch, rate)
    return urllib.request.urlopen(u, timeout=30).read()


def to_wav(mp3, path):
    c = av.open(io.BytesIO(mp3), format="mp3")
    chunks = []
    sr = 24000
    for f in c.decode(audio=0):
        a = f.to_ndarray()
        a = a.mean(axis=0) if a.ndim > 1 else a
        if a.dtype != np.int16:
            a = (np.clip(a, -1, 1) * 32767).astype(np.int16)
        chunks.append(a)
        sr = f.sample_rate
    pcm = np.concatenate(chunks)
    n = int(len(pcm) * 16000 / sr)
    pcm = pcm[(np.arange(n) * sr / 16000).astype(int)]
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes(pcm.astype(np.int16).tobytes())


def main():
    adb(["connect", "192.168.137.254:5555"]); time.sleep(1)
    adb(["forward", "tcp:18899", "tcp:8899"])
    results = []
    for idx, (name, text) in enumerate(CASES):
        wav = "q_%02d.wav" % idx
        try:
            to_wav(tts(text), wav)
        except Exception as e:
            print("[%02d] %s TTS失败 %s" % (idx, name, e), flush=True)
            continue
        adb(["push", wav, "/data/local/tmp/q.wav"])
        # 用生产同款识别 API
        req = urllib.request.Request(BASE + "/api/selftest",
              data=json.dumps({"path": "/data/local/tmp/q.wav"}).encode(),
              headers={"Content-Type": "application/json"})
        d = json.loads(urllib.request.urlopen(req, timeout=40).read())
        q = d.get("text", "")
        # 拿回答
        req2 = urllib.request.Request(BASE + "/api/ask",
              data=json.dumps({"text": q}).encode(),
              headers={"Content-Type": "application/json"})
        d["answer"] = json.loads(urllib.request.urlopen(req2, timeout=40).read()).get("answer", "")
        results.append({"idx": idx, "name": name, "expect": text, **d})
        print("[%02d] %-8s 识别=%-22s 答=%s" %
              (idx, name, d.get("text", "")[:22], d.get("answer", "")[:40]), flush=True)
    with io.open("dialog_batch_result.json", "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
