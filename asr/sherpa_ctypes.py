# -*- coding: utf-8 -*-
"""sherpa-onnx C API ctypes 绑定 —— 替代 Java HTTP 服务(8898)

直接加载 libsherpa-onnx-c-api.so，Python 进程内完成 ASR/KWS/Paraformer。
去掉 Java IPC 开销，单进程架构。

模型路径：
  CTC streaming:  /data/local/tmp/sherpa/models/sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01
  KWS:           /data/local/tmp/sherpa/models/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01
  Paraformer:    /data/local/tmp/sherpa/models/sherpa-onnx-paraformer-zh-int8-2025-10-07
"""
import ctypes, os, time

# ---------- 加载动态库 ----------
# .so 已复制到 voicebot 目录，避免 APK 路径变动和系统库冲突
_lib_dir = "/data/local/tmp/voicebot"
ctypes.CDLL(_lib_dir + "/libonnxruntime.so")
_lib = ctypes.CDLL(_lib_dir + "/libsherpa-onnx-c-api.so")

# ---------- 结构体定义 ----------

class FeatureConfig(ctypes.Structure):
    _fields_ = [("sample_rate", ctypes.c_int32), ("feature_dim", ctypes.c_int32)]

class OnlineTransducerModelConfig(ctypes.Structure):
    _fields_ = [("encoder", ctypes.c_char_p), ("decoder", ctypes.c_char_p), ("joiner", ctypes.c_char_p)]

class OnlineParaformerModelConfig(ctypes.Structure):
    _fields_ = [("encoder", ctypes.c_char_p), ("decoder", ctypes.c_char_p)]

class OnlineZipformer2CtcModelConfig(ctypes.Structure):
    _fields_ = [("model", ctypes.c_char_p)]

class OnlineNemoCtcModelConfig(ctypes.Structure):
    _fields_ = [("model", ctypes.c_char_p)]

class OnlineToneCtcModelConfig(ctypes.Structure):
    _fields_ = [("model", ctypes.c_char_p)]

class OnlineModelConfig(ctypes.Structure):
    _fields_ = [
        ("transducer", OnlineTransducerModelConfig),
        ("paraformer", OnlineParaformerModelConfig),
        ("zipformer2_ctc", OnlineZipformer2CtcModelConfig),
        ("tokens", ctypes.c_char_p),
        ("num_threads", ctypes.c_int32),
        ("provider", ctypes.c_char_p),
        ("debug", ctypes.c_int32),
        ("model_type", ctypes.c_char_p),
        ("modeling_unit", ctypes.c_char_p),
        ("bpe_vocab", ctypes.c_char_p),
        ("tokens_buf", ctypes.c_char_p),
        ("tokens_buf_size", ctypes.c_int32),
        ("nemo_ctc", OnlineNemoCtcModelConfig),
        ("t_one_ctc", OnlineToneCtcModelConfig),
    ]

class OnlineRecognizerConfig(ctypes.Structure):
    _fields_ = [
        ("feat_config", FeatureConfig),
        ("model_config", OnlineModelConfig),
        ("decoding_method", ctypes.c_char_p),
        ("max_active_paths", ctypes.c_int32),
        ("enable_endpoint", ctypes.c_int32),
        ("rule1_min_trailing_silence", ctypes.c_float),
        ("rule2_min_trailing_silence", ctypes.c_float),
        ("rule3_min_utterance_length", ctypes.c_float),
        ("hotwords_file", ctypes.c_char_p),
        ("hotwords_score", ctypes.c_float),
        ("rule_fsts", ctypes.c_char_p),
        ("rule_fars", ctypes.c_char_p),
        ("blank_penalty", ctypes.c_float),
    ]

class OfflineParaformerModelConfig(ctypes.Structure):
    _fields_ = [("model", ctypes.c_char_p)]

class OfflineModelConfig(ctypes.Structure):
    _fields_ = [
        ("paraformer", OfflineParaformerModelConfig),
        ("tokens", ctypes.c_char_p),
        ("num_threads", ctypes.c_int32),
        ("debug", ctypes.c_int32),
        ("provider", ctypes.c_char_p),
    ]

class OfflineRecognizerConfig(ctypes.Structure):
    _fields_ = [
        ("feat_config", FeatureConfig),
        ("model_config", OfflineModelConfig),
        ("decoding_method", ctypes.c_char_p),
        ("max_active_paths", ctypes.c_int32),
    ]

class KeywordSpotterConfig(ctypes.Structure):
    _fields_ = [
        ("feat_config", FeatureConfig),
        ("model_config", OnlineModelConfig),
        ("max_active_paths", ctypes.c_int32),
        ("num_trailing_blanks", ctypes.c_int32),
        ("keywords_score", ctypes.c_float),
        ("keywords_threshold", ctypes.c_float),
        ("keywords_file", ctypes.c_char_p),
    ]

# ---------- 结果结构体 ----------

class OnlineRecognizerResult(ctypes.Structure):
    _fields_ = [
        ("text", ctypes.c_char_p),
        ("tokens", ctypes.c_char_p),
        ("tokens_arr", ctypes.POINTER(ctypes.c_char_p)),
        ("timestamps", ctypes.POINTER(ctypes.c_float)),
        ("count", ctypes.c_int32),
        ("json", ctypes.c_char_p),
    ]

class KeywordResult(ctypes.Structure):
    _fields_ = [
        ("keyword", ctypes.c_char_p),
        ("tokens", ctypes.c_char_p),
        ("tokens_arr", ctypes.POINTER(ctypes.c_char_p)),
        ("count", ctypes.c_int32),
        ("timestamps", ctypes.POINTER(ctypes.c_float)),
        ("start_time", ctypes.c_float),
        ("json", ctypes.c_char_p),
    ]

# ---------- 函数签名 ----------

_lib.SherpaOnnxCreateOnlineRecognizer.argtypes = [ctypes.POINTER(OnlineRecognizerConfig)]
_lib.SherpaOnnxCreateOnlineRecognizer.restype = ctypes.c_void_p
_lib.SherpaOnnxDestroyOnlineRecognizer.argtypes = [ctypes.c_void_p]
_lib.SherpaOnnxDestroyOnlineRecognizer.restype = None
_lib.SherpaOnnxCreateOnlineStream.argtypes = [ctypes.c_void_p]
_lib.SherpaOnnxCreateOnlineStream.restype = ctypes.c_void_p
_lib.SherpaOnnxDestroyOnlineStream.argtypes = [ctypes.c_void_p]
_lib.SherpaOnnxDestroyOnlineStream.restype = None
_lib.SherpaOnnxOnlineStreamAcceptWaveform.argtypes = [ctypes.c_void_p, ctypes.c_int32, ctypes.POINTER(ctypes.c_float), ctypes.c_int32]
_lib.SherpaOnnxOnlineStreamAcceptWaveform.restype = None
_lib.SherpaOnnxIsOnlineStreamReady.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_lib.SherpaOnnxIsOnlineStreamReady.restype = ctypes.c_int32
_lib.SherpaOnnxDecodeOnlineStream.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_lib.SherpaOnnxDecodeOnlineStream.restype = None
_lib.SherpaOnnxGetOnlineStreamResult.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_lib.SherpaOnnxGetOnlineStreamResult.restype = ctypes.POINTER(OnlineRecognizerResult)
_lib.SherpaOnnxDestroyOnlineRecognizerResult.argtypes = [ctypes.POINTER(OnlineRecognizerResult)]
_lib.SherpaOnnxDestroyOnlineRecognizerResult.restype = None
_lib.SherpaOnnxOnlineStreamReset.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_lib.SherpaOnnxOnlineStreamReset.restype = None
_lib.SherpaOnnxOnlineStreamInputFinished.argtypes = [ctypes.c_void_p]
_lib.SherpaOnnxOnlineStreamInputFinished.restype = None

_lib.SherpaOnnxCreateKeywordSpotter.argtypes = [ctypes.POINTER(KeywordSpotterConfig)]
_lib.SherpaOnnxCreateKeywordSpotter.restype = ctypes.c_void_p
_lib.SherpaOnnxDestroyKeywordSpotter.argtypes = [ctypes.c_void_p]
_lib.SherpaOnnxDestroyKeywordSpotter.restype = None
_lib.SherpaOnnxCreateKeywordStream.argtypes = [ctypes.c_void_p]
_lib.SherpaOnnxCreateKeywordStream.restype = ctypes.c_void_p
_lib.SherpaOnnxIsKeywordStreamReady.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_lib.SherpaOnnxIsKeywordStreamReady.restype = ctypes.c_int32
_lib.SherpaOnnxDecodeKeywordStream.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_lib.SherpaOnnxDecodeKeywordStream.restype = None
_lib.SherpaOnnxResetKeywordStream.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_lib.SherpaOnnxResetKeywordStream.restype = None
_lib.SherpaOnnxGetKeywordResult.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_lib.SherpaOnnxGetKeywordResult.restype = ctypes.POINTER(KeywordResult)
_lib.SherpaOnnxDestroyKeywordResult.argtypes = [ctypes.POINTER(KeywordResult)]
_lib.SherpaOnnxDestroyKeywordResult.restype = None

_lib.SherpaOnnxCreateOfflineRecognizer.argtypes = [ctypes.POINTER(OfflineRecognizerConfig)]
_lib.SherpaOnnxCreateOfflineRecognizer.restype = ctypes.c_void_p
_lib.SherpaOnnxDestroyOfflineRecognizer.argtypes = [ctypes.c_void_p]
_lib.SherpaOnnxDestroyOfflineRecognizer.restype = None
_lib.SherpaOnnxCreateOfflineStream.argtypes = [ctypes.c_void_p]
_lib.SherpaOnnxCreateOfflineStream.restype = ctypes.c_void_p
_lib.SherpaOnnxDestroyOfflineStream.argtypes = [ctypes.c_void_p]
_lib.SherpaOnnxDestroyOfflineStream.restype = None
_lib.SherpaOnnxAcceptWaveformOffline.argtypes = [ctypes.c_void_p, ctypes.c_int32, ctypes.POINTER(ctypes.c_float), ctypes.c_int32]
_lib.SherpaOnnxAcceptWaveformOffline.restype = None
_lib.SherpaOnnxDecodeOfflineStream.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_lib.SherpaOnnxDecodeOfflineStream.restype = None
_lib.SherpaOnnxGetOfflineStreamResult.argtypes = [ctypes.c_void_p]
_lib.SherpaOnnxGetOfflineStreamResult.restype = ctypes.c_char_p
_lib.SherpaOnnxDestroyOfflineRecognizerResult.argtypes = [ctypes.c_char_p]
_lib.SherpaOnnxDestroyOfflineRecognizerResult.restype = None

# ---------- 模型路径 ----------
CTC_DIR = "/data/local/tmp/sherpa/models/sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01"
KWS_DIR = "/data/local/tmp/sherpa/models/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01"
PARAFORMER_DIR = "/data/local/tmp/sherpa/models/sherpa-onnx-paraformer-zh-int8-2025-10-07"

# ---------- 全局实例 ----------
_asr_rec = None        # OnlineRecognizer (CTC streaming)
_kws = None            # KeywordSpotter
_asr_lock = __import__("threading").Lock()


def _b(s):
    """encode string to c_char_p"""
    return s.encode("utf-8") if s else None


def init_asr():
    """预创建 OnlineRecognizer (CTC streaming)"""
    global _asr_rec
    cfg = OnlineRecognizerConfig()
    cfg.feat_config.sample_rate = 16000
    cfg.feat_config.feature_dim = 80
    cfg.model_config.zipformer2_ctc.model = _b(os.path.join(CTC_DIR, "model.int8.onnx"))
    cfg.model_config.tokens = _b(os.path.join(CTC_DIR, "tokens.txt"))
    cfg.model_config.num_threads = 1
    cfg.model_config.provider = _b("cpu")
    cfg.model_config.debug = 0
    cfg.decoding_method = _b("greedy_search")
    cfg.max_active_paths = 4
    cfg.enable_endpoint = 0
    cfg.hotwords_file = _b(os.path.join(CTC_DIR, "hotwords.txt"))
    cfg.hotwords_score = 1.5
    _asr_rec = _lib.SherpaOnnxCreateOnlineRecognizer(ctypes.byref(cfg))
    if not _asr_rec:
        raise RuntimeError("OnlineRecognizer create failed")
    return _asr_rec


def init_kws():
    """预创建 KeywordSpotter"""
    global _kws
    cfg = KeywordSpotterConfig()
    cfg.feat_config.sample_rate = 16000
    cfg.feat_config.feature_dim = 80
    # transducer model for KWS
    cfg.model_config.transducer.encoder = _b(os.path.join(KWS_DIR, "encoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx"))
    cfg.model_config.transducer.decoder = _b(os.path.join(KWS_DIR, "decoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx"))
    cfg.model_config.transducer.joiner = _b(os.path.join(KWS_DIR, "joiner-epoch-12-avg-2-chunk-16-left-64.int8.onnx"))
    cfg.model_config.tokens = _b(os.path.join(KWS_DIR, "tokens.txt"))
    cfg.model_config.num_threads = 1
    cfg.model_config.debug = 0
    cfg.max_active_paths = 4
    cfg.num_trailing_blanks = 2
    cfg.keywords_score = 2.0
    cfg.keywords_threshold = 0.25
    cfg.keywords_file = _b(os.path.join(KWS_DIR, "keywords.txt"))
    _kws = _lib.SherpaOnnxCreateKeywordSpotter(ctypes.byref(cfg))
    if not _kws:
        raise RuntimeError("KeywordSpotter create failed")
    return _kws


def decode_streaming(pcm_bytes, on_partial=None):
    """流式 CTC 解码：喂 PCM，分块解码，返回 (text, )。
    on_partial(text) 回调 partial 结果。
    """
    import array
    arr = array.array("h")
    arr.frombytes(pcm_bytes[:len(pcm_bytes) // 2 * 2])
    audio = (ctypes.c_float * len(arr))()
    for i in range(len(arr)):
        audio[i] = arr[i] / 32768.0

    with _asr_lock:
        if _asr_rec is None:
            _asr_rec = init_asr()
        stream = _lib.SherpaOnnxCreateOnlineStream(_asr_rec)
        chunk_size = 1600  # 100ms
        last_text = ""
        for i in range(0, len(audio), chunk_size):
            chunk = audio[i:i + chunk_size]
            _lib.SherpaOnnxOnlineStreamAcceptWaveform(stream, 16000, chunk, len(chunk))
            while _lib.SherpaOnnxIsOnlineStreamReady(_asr_rec, stream):
                _lib.SherpaOnnxDecodeOnlineStream(_asr_rec, stream)
            r = _lib.SherpaOnnxGetOnlineStreamResult(_asr_rec, stream)
            if r:
                text = r.contents.text.decode("utf-8", errors="replace") if r.contents.text else ""
                if text and text != last_text and on_partial:
                    on_partial(text)
                    last_text = text
        # silence tail (0.5s)
        tail = (ctypes.c_float * 8000)()
        _lib.SherpaOnnxOnlineStreamAcceptWaveform(stream, 16000, tail, 8000)
        while _lib.SherpaOnnxIsOnlineStreamReady(_asr_rec, stream):
            _lib.SherpaOnnxDecodeOnlineStream(_asr_rec, stream)
        r = _lib.SherpaOnnxGetOnlineStreamResult(_asr_rec, stream)
        text = ""
        if r:
            text = r.contents.text.decode("utf-8", errors="replace") if r.contents.text else ""
            _lib.SherpaOnnxDestroyOnlineRecognizerResult(r)
        _lib.SherpaOnnxDestroyOnlineStream(stream)
    return text


# ---------- 增量流式接口（录音循环中边录边解码） ----------

_asr_stream = None  # 当前活跃的 OnlineStream handle

def asr_stream_open():
    """打开一个流式 ASR 会话，返回 stream handle"""
    global _asr_stream
    with _asr_lock:
        if _asr_rec is None:
            _asr_rec = init_asr()
        _asr_stream = _lib.SherpaOnnxCreateOnlineStream(_asr_rec)
    return _asr_stream


def asr_stream_feed(pcm_bytes):
    """喂一块 PCM 到当前流，返回 partial 文本"""
    global _asr_stream
    if not _asr_stream:
        return ""
    import array
    arr = array.array("h")
    arr.frombytes(pcm_bytes[:len(pcm_bytes) // 2 * 2])
    audio = (ctypes.c_float * len(arr))()
    for i in range(len(arr)):
        audio[i] = arr[i] / 32768.0
    chunk_size = 1600
    text = ""
    for i in range(0, len(audio), chunk_size):
        chunk = audio[i:i + chunk_size]
        _lib.SherpaOnnxOnlineStreamAcceptWaveform(_asr_stream, 16000, chunk, len(chunk))
        while _lib.SherpaOnnxIsOnlineStreamReady(_asr_rec, _asr_stream):
            _lib.SherpaOnnxDecodeOnlineStream(_asr_rec, _asr_stream)
        r = _lib.SherpaOnnxGetOnlineStreamResult(_asr_rec, _asr_stream)
        if r:
            text = r.contents.text.decode("utf-8", errors="replace") if r.contents.text else ""
            _lib.SherpaOnnxDestroyOnlineRecognizerResult(r)
    return text


def asr_stream_close():
    """关闭流式会话，返回 final 文本"""
    global _asr_stream
    if not _asr_stream:
        return ""
    # silence tail
    tail = (ctypes.c_float * 8000)()
    _lib.SherpaOnnxOnlineStreamAcceptWaveform(_asr_stream, 16000, tail, 8000)
    while _lib.SherpaOnnxIsOnlineStreamReady(_asr_rec, _asr_stream):
        _lib.SherpaOnnxDecodeOnlineStream(_asr_rec, _asr_stream)
    r = _lib.SherpaOnnxGetOnlineStreamResult(_asr_rec, _asr_stream)
    text = ""
    if r:
        text = r.contents.text.decode("utf-8", errors="replace") if r.contents.text else ""
        _lib.SherpaOnnxDestroyOnlineRecognizerResult(r)
    _lib.SherpaOnnxDestroyOnlineStream(_asr_stream)
    _asr_stream = None
    return text


def decode_kws(pcm_bytes):
    """KWS 唤醒词检测：喂 PCM，逐块解码，返回命中的关键词或空串。"""
    import array
    arr = array.array("h")
    arr.frombytes(pcm_bytes[:len(pcm_bytes) // 2 * 2])
    audio = (ctypes.c_float * len(arr))()
    for i in range(len(arr)):
        audio[i] = arr[i] / 32768.0

    with _asr_lock:
        if _kws is None:
            _kws = init_kws()
        stream = _lib.SherpaOnnxCreateKeywordStream(_kws)
        chunk_size = 1600
        keyword = ""
        for i in range(0, len(audio), chunk_size):
            chunk = audio[i:i + chunk_size]
            _lib.SherpaOnnxOnlineStreamAcceptWaveform(stream, 16000, chunk, len(chunk))
            while _lib.SherpaOnnxIsKeywordStreamReady(_kws, stream):
                _lib.SherpaOnnxDecodeKeywordStream(_kws, stream)
            r = _lib.SherpaOnnxGetKeywordResult(_kws, stream)
            if r:
                kw = r.contents.keyword.decode("utf-8", errors="replace") if r.contents.keyword else ""
                if kw:
                    keyword = kw
                    _lib.SherpaOnnxDestroyKeywordResult(r)
                    break
                _lib.SherpaOnnxDestroyKeywordResult(r)
        _lib.SherpaOnnxDestroyOnlineStream(stream)
    return keyword


def decode_paraformer(pcm_bytes):
    """Paraformer 离线解码：一次性喂入，返回文本。"""
    import array
    arr = array.array("h")
    arr.frombytes(pcm_bytes[:len(pcm_bytes) // 2 * 2])
    audio = (ctypes.c_float * len(arr))()
    for i in range(len(arr)):
        audio[i] = arr[i] / 32768.0

    cfg = OfflineRecognizerConfig()
    cfg.feat_config.sample_rate = 16000
    cfg.feat_config.feature_dim = 80
    cfg.model_config.paraformer.model = _b(os.path.join(PARAFORMER_DIR, "model.int8.onnx"))
    cfg.model_config.tokens = _b(os.path.join(PARAFORMER_DIR, "tokens.txt"))
    cfg.model_config.num_threads = 1
    cfg.model_config.debug = 0
    cfg.model_config.provider = _b("cpu")
    cfg.decoding_method = _b("greedy_search")
    cfg.max_active_paths = 4

    rec = _lib.SherpaOnnxCreateOfflineRecognizer(ctypes.byref(cfg))
    if not rec:
        return ""
    try:
        stream = _lib.SherpaOnnxCreateOfflineStream(rec)
        _lib.SherpaOnnxAcceptWaveformOffline(stream, 16000, audio, len(audio))
        _lib.SherpaOnnxDecodeOfflineStream(rec, stream)
        json_str = _lib.SherpaOnnxGetOfflineStreamResult(stream)
        text = ""
        if json_str:
            try:
                import json as _json
                d = _json.loads(json_str.decode("utf-8", errors="replace"))
                text = d.get("text", "")
            except Exception:
                text = json_str.decode("utf-8", errors="replace")
        _lib.SherpaOnnxDestroyOfflineRecognizerResult(json_str)
        _lib.SherpaOnnxDestroyOfflineStream(stream)
        return text
    finally:
        _lib.SherpaOnnxDestroyOfflineRecognizer(rec)
