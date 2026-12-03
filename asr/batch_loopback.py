# -*- coding: utf-8 -*-
"""批量外放测试：PC TTS 合成测试句 -> 喇叭播放 -> 设备拾音 -> 抓日志汇总。
只在允许外放时段运行。静默结果分析，不依赖人工。
"""
import io
import json
import re
import subprocess
import sys
import time
import urllib.request
import wave

import av
import numpy as np
import winsound

BASE = "http://127.0.0.1:18899"
LOG = "/data/local/tmp/voicebot/svc.log"
ADB = r"D:\workbuddy\2026-11-19-10-59-25\tools\platform-tools\adb.exe"

# 测试场景：唤醒词 + 各种问法
CASES = [
    ("天气", "肥鱼肥鱼，今天天气怎么样"),
    ("时间", "肥鱼肥鱼，现在几点了"),
    ("日期", "肥鱼肥鱼，今天星期几"),
    ("自我介绍", "肥鱼肥鱼，你是谁"),
    ("笑话", "肥鱼肥鱼，讲个笑话"),
    ("数学", "肥鱼肥鱼，一百二十三加四百五十六等于多少"),
    ("知识", "肥鱼肥鱼，光的速度是多少"),
    ("中文常识", "肥鱼肥鱼，中国首都是哪里"),
    ("闲聊", "肥鱼肥鱼，你好吗"),
    ("否定/无意义", "肥鱼肥鱼，啊啊啊"),
    ("长句", "肥鱼肥鱼，请告诉我今天成都的天气和现在的温度"),
    ("同音", "肥鱼肥鱼，今天天气怎么样"),
]


def logline(tag):
    subprocess.run([ADB, "shell", "su -c 'echo ===%s=== >> %s'" % (tag, LOG)],
                   capture_output=True)


def read_log_since():
    r = subprocess.run([ADB, "shell", "su -c 'cat %s'" % LOG],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout.splitlines()


def tts(text, voice="zh-CN-YunxiNeural", pitch=0, rate=-6):
    u = BASE + "/api/tts?text=" + urllib.request.quote(text)
    u += "&voice=" + voice + "&pitch=%d&rate=%d" % (pitch, rate)
    return urllib.request.urlopen(u, timeout=30).read()


def to_wav(mp3, path, gain_db=1.0):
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
    # 重采样到 16k（设备拾音链路按 16k 分析）
    n = int(len(pcm) * 16000 / sr)
    idx = (np.arange(n) * sr / 16000).astype(int)
    pcm = pcm[idx]
    # 按 RMS 归一化，不是按峰值：语音瞬时峰值高但平均能量低
    # （实测 peak=30000 的语音 RMS 只有 4293，纯音 RMS 22627）。
    # 设备唤醒看持续能量，把 RMS 拉到 16000（纯音的 70%），
    # 少量削波可接受——目标是让 Vosk 听到并识别唤醒词。
    rms = max(1.0, float(np.sqrt(np.mean(pcm.astype(float) ** 2))))
    pcm = np.clip(pcm.astype(float) * 16000 / rms, -32767, 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes(pcm.tobytes())
    return len(pcm) / 16000


def extract_turn(lines, tag):
    """取标记之后的 heard / turn / event 行"""
    try:
        i = max(j for j, x in enumerate(lines) if tag in x)
    except ValueError:
        return []
    out = []
    for x in lines[i + 1:]:
        if any(k in x for k in ["wake part", "wake 终稿", "turn peak", "event", "deepseek 首句"]):
            out.append(x[:160])
    return out


def main():
    subprocess.run([ADB, "connect", "192.168.137.254:5555"], capture_output=True)
    time.sleep(1)
    subprocess.run([ADB, "forward", "tcp:18899", "tcp:8899"], capture_output=True)
    results = []
    for idx, (name, text) in enumerate(CASES):
        tag = "BATCH_%02d" % idx
        logline(tag)
        time.sleep(0.3)
        wav = "batch_%02d.wav" % idx
        try:
            mp3 = tts(text)
            dur = to_wav(mp3, wav)
        except Exception as e:
            print("[%02d] %s TTS失败 %s" % (idx, name, e), flush=True)
            continue
        # 外放
        t = time.time()
        winsound.PlaySound(wav, winsound.SND_FILENAME)   # 同步播放，播完才返回
        time.sleep(7)   # 识别 + 回答 + TTS 的余量
        lines = read_log_since()
        ev = extract_turn(lines, tag)
        results.append((idx, name, text, dur, ev))
        print("[%02d] %s 播放%.1fs 抓到%d行" % (idx, name, dur, len(ev)), flush=True)
    # 汇总
    print("\n" + "=" * 70)
    for idx, name, text, dur, ev in results:
        print("\n[%02d] %s  预期:%s" % (idx, name, text))
        for x in ev[-8:]:
            print("   ", x)
    with io.open("batch_result.json", "w", encoding="utf-8") as f:
        json.dump([{"idx": i, "name": n, "text": t, "dur": d, "log": e}
                   for i, n, t, d, e in results], f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
