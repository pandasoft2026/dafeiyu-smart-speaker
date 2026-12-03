# -*- coding: utf-8 -*-
"""生成唤醒词测试音频（16k 单声道 wav），用 tinyplay 从设备扬声器放出，
麦克风拾取 = 等价真人喊 waking word。"""
import struct, sys, wave, array, math

def gen_wake(path, words, dur_each=0.42, gap=0.12):
    SR=16000
    # 每个字用不同基频的简单共振峰合成，模拟人声节奏（不是真人，但够 Vosk 识别）
    # 实际上我们用真 TTS：从 /api/tts 拿 mp3 不现实（设备无解码），
    # 这里只能做正弦串——Vosk 识别率会很低。
    # 所以改方案：测试音频由 PC 端 edge-tts 生成后推到设备。
    pass

if __name__ == "__main__":
    print("see PC-side generator")
