# -*- coding: utf-8 -*-
"""sherpa-onnx armv7 C API POC（静默，不播放声音）。
用真人录音验证 zipformer-small-ctc-int8 模型能否在本机跑通并识别。
"""
import array
import ctypes
import os
import sys
import time
import wave

BASE = "/data/local/tmp"
SH = BASE + "/sherpa-onnx-v2.0.3-android-armeabi-v7a-termux-shared"
MD = BASE + "/sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01"
LIB = SH + "/lib/libsherpa-onnx-c-api.so"


class FeatureConfig(ctypes.Structure):
    _fields_ = [("sample_rate", ctypes.c_int32), ("feature_dim", ctypes.c_int32)]


class TransducerCfg(ctypes.Structure):
    _fields_ = [("encoder", ctypes.c_char_p), ("decoder", ctypes.c_char_p),
                ("joiner", ctypes.c_char_p)]


class ParaformerCfg(ctypes.Structure):
    _fields_ = [("encoder", ctypes.c_char_p), ("decoder", ctypes.c_char_p)]


class Zipformer2CtcCfg(ctypes.Structure):
    _fields_ = [("model", ctypes.c_char_p)]


class NeMoCfg(ctypes.Structure):
    _fields_ = [("model", ctypes.c_char_p)]


class ToneCfg(ctypes.Structure):
    _fields_ = [("model", ctypes.c_char_p)]


class ModelConfig(ctypes.Structure):
    _fields_ = [("transducer", TransducerCfg), ("paraformer", ParaformerCfg),
                ("zipformer2_ctc", Zipformer2CtcCfg),
                ("tokens", ctypes.c_char_p), ("num_threads", ctypes.c_int32),
                ("provider", ctypes.c_char_p), ("debug", ctypes.c_int32),
                ("model_type", ctypes.c_char_p), ("modeling_unit", ctypes.c_char_p),
                ("bpe_vocab", ctypes.c_char_p),
                ("tokens_buf", ctypes.c_char_p), ("tokens_buf_size", ctypes.c_int32),
                ("nemo_ctc", NeMoCfg), ("tone_ctc", ToneCfg)]


class CtcFstCfg(ctypes.Structure):
    _fields_ = [("graph", ctypes.c_char_p), ("max_active", ctypes.c_int32)]


class HomophoneCfg(ctypes.Structure):
    _fields_ = [("dict_dir", ctypes.c_char_p), ("lexicon", ctypes.c_char_p),
                ("rule_fsts", ctypes.c_char_p)]


class RecognizerConfig(ctypes.Structure):
    _fields_ = [("feat_config", FeatureConfig), ("model_config", ModelConfig),
                ("decoding_method", ctypes.c_char_p),
                ("max_active_paths", ctypes.c_int32),
                ("enable_endpoint", ctypes.c_int32),
                ("rule1_min_trailing_silence", ctypes.c_float),
                ("rule2_min_trailing_silence", ctypes.c_float),
                ("rule3_min_utterance_length", ctypes.c_float),
                ("hotwords_file", ctypes.c_char_p),
                ("hotwords_score", ctypes.c_float),
                ("ctc_fst_decoder_config", CtcFstCfg),
                ("rule_fsts", ctypes.c_char_p), ("rule_fars", ctypes.c_char_p),
                ("blank_penalty", ctypes.c_float),
                ("hotwords_buf", ctypes.c_char_p), ("hotwords_buf_size", ctypes.c_int32),
                ("hr", HomophoneCfg)]


class Result(ctypes.Structure):
    _fields_ = [("text", ctypes.c_char_p), ("tokens", ctypes.c_char_p),
                ("tokens_arr", ctypes.POINTER(ctypes.c_char_p)),
                ("timestamps", ctypes.POINTER(ctypes.c_float)),
                ("count", ctypes.c_int32), ("json", ctypes.c_char_p)]


def read_wav_mono(path):
    with wave.open(path, "rb") as w:
        nch = w.getnchannels()
        a = array.array("h")
        a.frombytes(w.readframes(w.getnframes()))
    if nch > 1:
        ch = len(a) // nch
        mono = array.array("h", [0]) * ch
        for c in range(nch):
            for i in range(ch):
                mono[i] += a[i * nch + c] // nch
        a = mono
    return a


def main():
    wav = sys.argv[1] if len(sys.argv) > 1 else BASE + "/voicebot/keep_user1.wav"
    print("加载库", LIB, flush=True)
    lib = ctypes.CDLL(LIB)
    lib.SherpaOnnxCreateOnlineRecognizer.restype = ctypes.c_void_p
    lib.SherpaOnnxCreateOnlineRecognizer.argtypes = [ctypes.POINTER(RecognizerConfig)]
    lib.SherpaOnnxCreateOnlineStream.restype = ctypes.c_void_p
    lib.SherpaOnnxCreateOnlineStream.argtypes = [ctypes.c_void_p]
    lib.SherpaOnnxAcceptWaveformOnline.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                                  ctypes.c_float, ctypes.c_void_p, ctypes.c_int32]
    lib.SherpaOnnxDecodeOnlineStream.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    lib.SherpaOnnxGetOnlineStreamResult.restype = ctypes.POINTER(Result)
    lib.SherpaOnnxGetOnlineStreamResult.argtypes = [ctypes.c_void_p, ctypes.c_void_p]

    cfg = RecognizerConfig()
    cfg.feat_config.sample_rate = 16000
    cfg.feat_config.feature_dim = 80
    cfg.model_config.zipformer2_ctc.model = (MD + "/model.int8.onnx").encode()
    cfg.model_config.tokens = (MD + "/tokens.txt").encode()
    cfg.model_config.num_threads = 1
    cfg.model_config.model_type = b"zipformer2_ctc"
    cfg.decoding_method = b"greedy_search"
    cfg.max_active_paths = 4
    cfg.enable_endpoint = 0

    t0 = time.time()
    rec = lib.SherpaOnnxCreateOnlineRecognizer(ctypes.byref(cfg))
    print("creating recognizer: %.2fs ptr=%s" % (time.time() - t0, rec), flush=True)
    if not rec:
        print("FAILED to create recognizer")
        return

    stream = lib.SherpaOnnxCreateOnlineStream(rec)
    pcm = read_wav_mono(wav)
    print("audio %.2fs" % (len(pcm) / 16000))

    t0 = time.time()
    CH = 1600
    for i in range(0, len(pcm), CH):
        b = pcm[i:i + CH].tobytes()
        lib.SherpaOnnxAcceptWaveformOnline(rec, stream, ctypes.c_float(16000),
                                           ctypes.c_char_p(b), len(b) // 2)
        lib.SherpaOnnxDecodeOnlineStream(rec, stream)
    dt = time.time() - t0
    r = lib.SherpaOnnxGetOnlineStreamResult(rec, stream)
    txt = r.contents.text.decode("utf-8", "replace") if r else ""
    print("RESULT %r  decode %.2fs  RTF=%.3f" % (txt, dt, dt / (len(pcm) / 16000)), flush=True)


if __name__ == "__main__":
    main()
