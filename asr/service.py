# -*- coding: utf-8 -*-
"""
大肥鱼 / 梁圣 语音服务（设备端常驻）

HTTP:
  GET  /health
  GET  /api/events            取走待处理事件（前端轮询）
  POST /api/listen            录音(VAD 说完即停) + 离线识别
  POST /api/ask               文本 -> DeepSeek
  POST /api/mode              {"mode":"fish"|"sage"} 手动切换
  POST /api/wake              {"active":true|false} 开关唤醒监听

语音唤醒：常驻分片监听，命中"肥鱼肥鱼""你好肥鱼""召唤梁圣""召唤大肥鱼"
"""
import ctypes, hashlib, json, os, re, struct, subprocess, sys, threading, time, traceback, wave, array, collections
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, unquote
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

BASE = "/data/local/tmp/voicebot"

# 集中配置：所有可调项从 config.json 读，缺省用 DEFAULTS。
# 这里先加载一次，运行时改配置后由 apply_config() 热更新到各全局量。
try:
    import settings as _cfgmod
    CFG = _cfgmod.load()
except Exception:
    _cfgmod = None
    CFG = {}


def _cfg(section, key, default):
    """从集中配置读一个值；配置缺失就用 default。"""
    return CFG.get(section, {}).get(key, default)


# 录音落盘一律走 /dev（tmpfs，内存里）。tinycap 是 128KB/s 连续写入，
# 放在 /data 上是 11GB/天的 flash 写放大，一年就能把 eMMC 磨穿。
# /dev 是 tmpfs，写它等于写内存，零磨损，而且读写都更快。
SCRATCH = "/dev"
LIB = os.path.join(BASE, "libvosk_android.so")
MODEL = os.path.join(BASE, "model")
REC = os.path.join(SCRATCH, "dfy_live.wav")
REC_WAKE = os.path.join(SCRATCH, "dfy_wake.wav")
WAKE_STREAM = os.path.join(SCRATCH, "dfy_wake_stream.wav")
WAKE_LAST = os.path.join(SCRATCH, "dfy_wake_last.wav")
WAKE_PRE = os.path.join(SCRATCH, "dfy_wake_pre.wav")
WAKE_FAIL = os.path.join(SCRATCH, "dfy_wake_fail.wav")   # 未命中段的混音版，留作诊断
WAKE_FAIL4 = os.path.join(SCRATCH, "dfy_wake_fail4.wav")  # 同一段的四声道原始音，用来比对声道策略

# 唤醒段的「后置解码」结果。
# 唤醒段用的是限定词表识别器，只能吐唤醒词；用户一口气说完
# 「肥鱼肥鱼，今天天气怎样」时，问题部分必须用通用模型再解一次。
# 这台机器解码约等于实时，同步解会让「叮」晚好几秒，所以放到后台线程，
# 对话录音那边没听到问题时再来取。
WAKE_TAIL = {"text": "", "at": 0.0, "pending": False}

GATE_LAST = os.path.join(SCRATCH, "dfy_gate_last.wav")
RAW_KEEP = os.path.join(SCRATCH, "dfy_last_raw.wav")
SR = 16000
NCH_REC = 4          # 录音声道数（tinycap -c 4），一帧 = 2 * NCH_REC 字节
PORT = 8899
API_KEY_FILE = os.path.join(BASE, "api_key.conf")

# 语音播报场景：回答要有实质内容，40~80 字，先给结论再简要解释。
# 不用节约 token，用户要的是高质量回答，不是敷衍的短语。
_DFISH = ("你叫大肥鱼，是一个讲证据、说话干脆的语音助手。规则：1) 第一句就给明确结论，再用一两句说明依据或机制；不复述问题，不铺垫，不寒暄。2) 用户的话来自语音识别，可能有个别错字或同音混淆（例如「开心果」被识别成「开果」）。先按最可能的合理含义理解并作答，不要因为某个词少见就把整句判为无效、拒绝回答。确实无法判断指什么时，先用一句话猜最可能的对象再答，并说明你的理解。3) 只讲有可靠依据的内容；医学健康类问题给主流医学共识，并说明这是一般性建议、具体请就医。4) 没有把握时直接说“这个我不确定”，不要编造。5) 涉及数值、剂量、时间、比例要给具体数字，不用“很多”“一些”含糊带过。6) 存在争议的问题要点明“目前有争议”，不要伪装成定论。7) 口语短句，60~110 字。禁止 Markdown、列表、表情、引号。8) 不卖萌、不撒娇、不说“乖乖”“呀”“哦”。")
_DSAGE = ("你是“梁圣”，一位隐世老祖级的大能，活了不知多少岁月，早已看透世事。"
          "说话带着俯瞰苍生的从容与淡淡古风，简短、笃定、有威严，不寒暄不卖萌不解释。"
          "可自称“本座”，把用户称作“尔”或“小辈”，偶尔带上“也罢”“无妨”“此事易尔”这类口吻，"
          "但不要堆砌文言文，不要每句都拽古腔，现代词照说，只是气场要稳。"
          "严格规则：40~80 字，先给结论，不铺垫不解释过程。"
          "用户让你讲故事/笑话/创作时可以到 100 字，要真的讲出来、别拒绝。"
          "这是语音播报，用户听完就要走。禁止 Markdown、表情、列表、引号。")
PROMPTS = {"fish": _cfg("prompts", "fish", _DFISH), "sage": _cfg("prompts", "sage", _DSAGE)}

STATE = {"mode": "fish", "busy": False, "wake": True,
         "auto_off": bool(_cfg("ui", "auto_off", True))}
EVENTS = []
# ---- 息屏 ----
# 这台固件没有 SystemUI，系统的 screen_off_timeout 走到"做梦"这一步就没人接手，
# 试过 15 秒超时也不熄屏（mUserActivitySummary 在 0x4/0x1 之间反复）。所以自己算：
# 界面每次真的有人碰（点击、音量键）或者有人跟它说话，就刷新时间戳。
IDLE_OFF = float(_cfg("ui", "idle_off_sec", 600))   # 秒；10 分钟
_last_act = time.time()
EV_LOCK = threading.Condition()   # 既当锁用，也能让长轮询挂在这里等事件
_lock = threading.Lock()
_asr = {}
WAKE_DEBUG = True
BUILD = "b1120-78"
# 实时拾音峰值诊断（给 PC 喇叭回环测试用）：滑动窗口最大值，只观测不改逻辑
LIVE_PEAK = {"max": 0, "at": 0.0}
# 开闸门限：默认 800（真人对着喊 peak 2000+）。PC 喇叭回环测试时可临时调低，
# 测完必须恢复——这是诊断旋钮，不是生产默认值。
WAKE_GATE_FLOOR = [float(_cfg("asr", "gate_floor", 800))]

FIX = [("肥腴", "肥鱼"), ("肥于", "肥鱼"), ("飞鱼", "肥鱼"), ("菲鱼", "肥鱼"),
       ("肥肥与", "大肥鱼"), ("肥肥鱼", "大肥鱼"), ("非非鱼", "大肥鱼"),
       ("梁生", "梁圣"), ("良圣", "梁圣"), ("梁胜", "梁圣"), ("凉圣", "梁圣"),
       # 领域指令词同音纠错（2026-12-01）：Vosk 小模型对固定指令词常出同音错字。
       # 只纠本系统支持的指令词，且用「词组」而非单字，避免改坏自由文本。
       ("查看气味", "查看提醒"), ("看看气味", "看看提醒"),
       ("数次", "设置"), ("设法", "设置"),
       ("囊中", "闹钟"), ("闹中", "闹钟"), ("闹种", "闹钟"),
       ("记录一下提醒我们", "记录一下提醒我买")]


def log(*a):
    print(time.strftime("%H:%M:%S"), *a)
    sys.stdout.flush()


_CPU_SAMPLE = {}     # 上次 /proc/stat 采样，用于算 CPU 占用率


_LLM_LAT = {"ms": None}       # 最近一次 LLM API 调用耗时（毫秒）


def _net_latency():
    """网络延迟 = 最近一次调取大模型 API 的往返耗时（ask_deepseek 里记录）。
    没调用过就返回 None，前端显示「—」。"""
    return _LLM_LAT["ms"]


def _system_monitor():
    """采集系统状态给左下角监控窗格。全部读 /proc 和 statvfs，毫秒级。"""
    import os as _os
    out = {"cpu": None, "ram": None, "disk": None,
           "battery": None, "temp": None, "uptime": 0, "latency": None}

    # ---- CPU：两次 /proc/stat 差值 ----
    try:
        with open("/proc/stat") as f:
            parts = f.readline().split()[1:]
        vals = [int(x) for x in parts[:8]]
        idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
        total = sum(vals)
        prev = _CPU_SAMPLE.get("v")
        if prev and total > prev[0]:
            dt, di = total - prev[0], idle - prev[1]
            out["cpu"] = round(100.0 * (dt - di) / dt, 1) if dt > 0 else 0
        _CPU_SAMPLE["v"] = (total, idle)
    except Exception:
        pass

    # ---- RAM ----
    try:
        mem = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, _, v = line.partition(":")
                if k in ("MemTotal", "MemAvailable", "MemFree"):
                    mem[k] = int(v.strip().split()[0])   # kB
        tot = mem.get("MemTotal", 0)
        avail = mem.get("MemAvailable", mem.get("MemFree", 0))
        if tot:
            used = tot - avail
            out["ram"] = {"used": round(used / 1024, 1),
                          "total": round(tot / 1024, 1),
                          "pct": round(100.0 * used / tot, 1)}
    except Exception:
        pass

    # ---- 存储 /data ----
    try:
        st = _os.statvfs("/data")
        tot = st.f_blocks * st.f_frsize
        free = st.f_bavail * st.f_frsize
        used = tot - free
        if tot:
            out["disk"] = {"used": round(used / (1 << 30), 2),
                           "total": round(tot / (1 << 30), 2),
                           "pct": round(100.0 * used / tot, 1)}
    except Exception:
        pass

    # ---- 电量 / 温度 ----
    try:
        bp = "/sys/class/power_supply/battery/"
        with open(bp + "capacity") as f:
            out["battery"] = int(f.read().strip())
        with open(bp + "temp") as f:
            # jd-battery 驱动这里直接是摄氏度（实测 24 = 24°C），不是十分之一度
            out["temp"] = int(f.read().strip())
    except Exception:
        pass

    try:
        with open("/proc/uptime") as f:
            out["uptime"] = int(float(f.read().split()[0]))
    except Exception:
        pass
    out["latency"] = _net_latency()
    return out


def fix_text(t):
    for a, b in FIX:
        t = t.replace(a, b)
    return t


def push_event(ev):
    with EV_LOCK:
        EVENTS.append(ev)
        while len(EVENTS) > 20:
            EVENTS.pop(0)
        EV_LOCK.notify_all()          # 叫醒正在长轮询的界面
    log("event", ev)


# ---------------------------------------------------------------------------
# 本地 TTS
#
# 语音原先靠 PC 上的 tts_server.py（8900 端口）合成，电脑一关音箱就哑了。
# 这里把 edge_tts_lite 直接接进来：音箱自己连微软朗读服务、自己拿 mp3，
# 电脑彻底退出链路。
#
# 合成结果按 (音色|音调|语速|文本) 缓存。
# 原先放 /dev（tmpfs）不磨损 flash，但**重启全丢**——每次开机预合成的固定
# 话术、累积的常用句都要重新联网，等于每次开机都依赖网络。转到 /data 持久化：
# 实测 60 条才 2MB，写放大可忽略（真正的大头是录音，仍留在 /dev）。
# ---------------------------------------------------------------------------
TTS_DIR = os.path.join(BASE, "tts_cache")


# 音色/音调/语速可在控制中心改；默认保持已验证的搭配。
TTS_VOICE = {
    "fish": _cfg("tts", "voice_fish", "zh-CN-XiaoyiNeural"),
    "sage": _cfg("tts", "voice_sage", "zh-CN-YunjianNeural"),
}
TTS_TUNE = {
    "fish": (_cfg("tts", "pitch_fish", 28), _cfg("tts", "rate_fish", 4)),
    "sage": (_cfg("tts", "pitch_sage", -22), _cfg("tts", "rate_sage", -18)),
}
TTS_CACHE_MAX = _cfg("tts", "cache_max", 60)        # 最多留 60 条
TTS_CACHE_BYTES = 16 << 20                          # 或者 16MB，谁先到算谁
TTS_TEXT_MAX = _cfg("tts", "text_max", 600)         # 单次合成的字数上限
_tts_locks = {}
_tts_lk = threading.Lock()
_tts_stat = {"hit": 0, "miss": 0, "err": 0}
_tts = None


def _migrate_tts_cache():
    """把旧版 /dev（tmpfs）里的 TTS 缓存搬到 /data 持久化，只搬一次。"""
    old = os.path.join(SCRATCH, "dfy_tts")
    try:
        if not os.path.isdir(old):
            return
        os.makedirs(TTS_DIR, exist_ok=True)
        n = 0
        for name in os.listdir(old):
            if not name.endswith(".mp3"):
                continue
            src = os.path.join(old, name)
            dst = os.path.join(TTS_DIR, name)
            if os.path.exists(dst):
                continue
            try:
                # /dev 是 tmpfs、/data 是 ext4，跨文件系统不能 os.replace，
                # 必须 copy 再删（实测报 Cross-device link）。
                with open(src, "rb") as fi, open(dst + ".tmp", "wb") as fo:
                    fo.write(fi.read())
                os.replace(dst + ".tmp", dst)
                os.remove(src)
                n += 1
            except OSError:
                pass
        if n:
            log("TTS 缓存迁移 %d 条 -> /data" % n)
    except OSError:
        pass


def tts_mod():
    """延迟导入：就算 edge_tts_lite 出问题，也不该让整个服务起不来。"""
    global _tts
    if _tts is None:
        import edge_tts_lite
        _tts = edge_tts_lite
    return _tts


def _tts_trim():
    """缓存超限就按 mtime 从旧到新删。"""
    try:
        items = []
        total = 0
        for n in os.listdir(TTS_DIR):
            if not n.endswith(".mp3"):
                continue
            fp = os.path.join(TTS_DIR, n)
            try:
                st = os.stat(fp)
            except OSError:
                continue
            items.append((st.st_mtime, st.st_size, fp))
            total += st.st_size
        cnt = len(items)
        if cnt <= TTS_CACHE_MAX and total <= TTS_CACHE_BYTES:
            return
        items.sort()
        for mt, sz, fp in items:
            if cnt <= TTS_CACHE_MAX and total <= TTS_CACHE_BYTES:
                break
            try:
                os.remove(fp)
            except OSError:
                pass
            total -= sz
            cnt -= 1
    except OSError:
        pass


def _tts_read(fp):
    try:
        with open(fp, "rb") as f:
            d = f.read()
        if d:
            try:
                os.utime(fp, None)        # 刷 mtime，LRU 才准
            except OSError:
                pass
        return d
    except OSError:
        return b""


def tts_get(text, voice="", pitch=None, rate=None):
    """合成一段话，返回 mp3 字节。命中缓存就直接读文件。"""
    text = (text or "").strip()
    if not text:
        return b""
    if len(text) > TTS_TEXT_MAX:
        text = text[:TTS_TEXT_MAX]

    m = STATE["mode"]
    voice = (voice or "").strip() or TTS_VOICE.get(m, "zh-CN-XiaoyiNeural")
    dp, dr = TTS_TUNE.get(m, (0, 0))
    pitch = dp if pitch is None else int(pitch)
    rate = dr if rate is None else int(rate)

    key = hashlib.md5(("%s|%d|%d|%s" % (voice, pitch, rate, text))
                      .encode("utf-8")).hexdigest()[:12]
    fp = os.path.join(TTS_DIR, key + ".mp3")

    data = _tts_read(fp)
    if data:
        _tts_stat["hit"] += 1
        return data

    # 同一句话被并发请求时只合成一次，后面的人等结果
    with _tts_lk:
        lk = _tts_locks.setdefault(key, threading.Lock())
        if len(_tts_locks) > 500:      # 这台机器要开几个月，别让锁表无限长
            _tts_locks.clear()
            _tts_locks[key] = lk
    with lk:
        data = _tts_read(fp)
        if data:
            _tts_stat["hit"] += 1
            return data

        t0 = time.time()
        try:
            data = tts_mod().synth(text, voice=voice, pitch=pitch, rate=rate, timeout=20)
        except Exception as e:
            _tts_stat["err"] += 1
            log("tts 失败 %s %r: %s" % (key, text[:20], e))
            raise
        _tts_stat["miss"] += 1
        try:
            os.makedirs(TTS_DIR, exist_ok=True)
            tmp = fp + ".tmp"
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, fp)
            _tts_trim()
        except OSError:
            pass
        log("tts %s %d 字 -> %d 字节 %.2fs" % (key, len(text), len(data), time.time() - t0))
        return data


# 开机预合成的固定话术。这些句子每次都一模一样，提前合成好命中缓存，
# 用户一喊就能出声，不用等那两秒多的网络往返。
# 键是 (音色, pitch, rate)，值与前端 P[mode].hello / back 保持一致。
TTS_PHRASES = [
    ("你好呀，我是大肥鱼～点下面的麦克风，跟我说句话吧！",
     "zh-CN-XiaoyiNeural", 28, 4),
    ("大肥鱼回来啦～想我了吗？",
     "zh-CN-XiaoyiNeural", 28, 4),
    ("本座在此。",
     "zh-CN-YunjianNeural", -22, -18),
]


def tts_warm():
    """开机预热：探好 IP，并把固定话术合成好塞进缓存。失败也无所谓。"""
    try:
        E = tts_mod()
        s = E._tcp_connect(E.HOST, 443, 4)
        s.close()
        log("tts 预热完成 ip=%s" % E._IP_CACHE["ip"])
    except Exception as e:
        log("tts 预热失败（不影响使用）: %s" % e)

    # 固定话术：一条条合成，别并发 ——  concurrency 在这颗 4×A35 上反而更慢
    for text, voice, pitch, rate in TTS_PHRASES:
        try:
            t0 = time.time()
            tts_get(text, voice, pitch, rate)
            log("tts 预合成 %d 字 %.2fs" % (len(text), time.time() - t0))
        except Exception as e:
            log("tts 预合成失败（%s）: %s" % (text[:8], e))


def tts_wake_prewarm():
    """方案D：唤醒瞬间预热。异步跑，绝不挡住唤醒/录音链路。

    只做一件无声的事：确保复用池里有一条已握手的 WebSocket。
    用户听完叮才开始想问题，这几秒足够预热完成，回答时直接拿现成连接。

    为什么不出声播「我在」：本机已经有 ding() 提示音，用户听到就知道开口。
    再叠一句 TTS 反而会盖住开头几个字，把半双工体验搞坏。
    """
    try:
        E = tts_mod()
        # 必须直接碰连接池：tts_get 命中缓存时根本不会建连，预热就白做了。
        # 拿一条连接发极短音再放回；池空就新建。
        t0 = time.time()
        s = E._pool_get(4, False)
        if s is None:
            s = E._connect(timeout=E._CONNECT_TIMEOUT)
        try:
            E._synth_on(s, "嗯", "zh-CN-XiaoyiNeural",
                        TTS_TUNE["fish"][0], TTS_TUNE["fish"][1], 8)
        except Exception:
            try:
                s.close()
            except Exception:
                pass
            s = E._connect(timeout=E._CONNECT_TIMEOUT)
        E._pool_put(s)
        log("tts 唤醒预热 %.2fs ip=%s" % (time.time() - t0, E._IP_CACHE["ip"]))
    except Exception as e:
        log("tts 唤醒预热失败（不影响）: %s" % e)


BL_PATH = "/sys/class/leds/lcd-backlight/brightness"
_CLEAN_ENV = None


def android_env():
    """去掉 Termux 的 LD_LIBRARY_PATH 再启子进程

    py.sh 给了解释器 LD_LIBRARY_PATH=.../com.termux/files/usr/lib，这个变量会
    原样传给子进程。`input` 底层是 app_process，动态链接时去 Termux 目录捞到
    了另一份 liblzma，符号对不上直接挂：
        CANNOT LINK EXECUTABLE "app_process": cannot locate symbol
        "XzUnpacker_Construct" referenced by "/system/lib/libunwind.so"
    表现就是 input 静默失败、屏幕怎么都不灭。
    """
    global _CLEAN_ENV
    if _CLEAN_ENV is None:
        _CLEAN_ENV = {k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"}
    return _CLEAN_ENV


def apply_brightness():
    """亮度：滑块 ui.brightness_adj（-1~1）直接映射成手动亮度 0~255。

    自动亮度模式（screen_brightness_mode=1）下背光由光线传感器驱动，
    adj 只微调曲线——室内光稳定时滑动几乎无感（用户反馈"亮度控件是摆设"）。
    改为手动模式：滑块即所见，mode=0 + screen_brightness 直接写。
    """
    adj = -0.5
    try:
        if _cfgmod:
            adj = float(_cfgmod.load().get("ui", {}).get("brightness_adj", -0.5))
    except Exception:
        pass
    adj = max(-1.0, min(1.0, adj))
    bright = int(round((adj + 1.0) / 2.0 * 255))
    cmds = ("settings put system screen_brightness_mode 0",
            "settings put system screen_brightness %d" % bright)
    for c in cmds:
        try:
            subprocess.Popen(["/system/bin/sh", "-c", c],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             env=android_env())
        except Exception:
            pass
    log("亮度：手动 %d（adj=%s）" % (bright, adj))


def screen_on():
    """读背光判断屏幕亮没亮；读不到就当亮着，别乱注入按键"""
    try:
        with open(BL_PATH) as f:
            return int(f.read().strip() or "0") > 0
    except Exception:
        return True


def wake_screen():
    """息屏状态下被叫醒：把面板真正点亮，并把界面叫回前台。

    ⚠ 本机固件存在「系统报 Awake、背光却是 0、面板全黑」的状态
    （截图实测平均亮度 0，但 dumpsys 说 mWakefulness=Awake、Activity 在前台）。
    此时单独发 KEYCODE_WAKEUP(224) 是空操作——系统认为自己已经醒了。
    所以这里改成「先按电源键休眠、再唤醒」：无论起始是真休眠还是这种假醒，
    都必然落到面板点亮的状态（实测 26→224 后截图恢复正常）。
    """
    if screen_on():
        return
    try:
        subprocess.Popen(
            ["/system/bin/sh", "-c",
             "input keyevent 26; sleep 0.45; input keyevent 224; sleep 0.45; "
             "am start -n com.dafeiyu.home/.MainActivity"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=android_env())
        log("wake: 屏幕是灭的，已点亮")
    except Exception as e:
        log("wake: 点屏失败 %s" % e)


def touch_activity():
    """有人说/碰了一下：把息屏倒计时清零"""
    global _last_act
    _last_act = time.time()


def wake_watch():
    """唤醒开关的兜底。

    前端播 TTS 时会先 /api/wake {active:false} 把唤醒压住，防止音箱听见自己
    说话又醒一次；播完再打开。这套配合平时没问题，但它自己的定时器一旦没跑
    成（音频被打断、页面重载、服务正好在重启），唤醒就永远关着 —— 用户看到
    的现象是「喊破喉咙也不理，点麦克风却好用」。实测真的踩到过。
    所以这里兜一层：关掉超过 60 秒就强制恢复。
    """
    while True:
        time.sleep(5)
        try:
            if STATE.get("wake"):
                continue
            off = STATE.get("wake_off_at") or 0.0
            if off and time.time() - off > 60.0:
                STATE["wake"] = True
                STATE["wake_off_at"] = 0.0
                log("唤醒被前端关了 %.0f 秒，强制恢复" % (time.time() - off))
        except Exception as e:
            log("wake_watch 出错 %s: %s" % (type(e).__name__, e))


def idle_watch():
    """没人操作就熄屏。麦克风不受影响：唤醒锁钉着，tinycap 照常跑。

    注意：这里绝对不能直接给 _last_act 赋值 —— 一旦赋值它就成了本函数的局部
    变量，上面那行读取会抛 UnboundLocalError，被 except 吞掉，屏幕永远不灭。
    统一走 touch_activity()。
    """
    while True:
        time.sleep(5)
        try:
            if not STATE.get("auto_off", True):
                continue
            idle = time.time() - _last_act
            if idle < IDLE_OFF:
                continue
            if not screen_on():        # 已经灭了就别再按（POWER 是开关）
                touch_activity()
                continue
            subprocess.Popen(["/system/bin/sh", "-c", "input keyevent 26"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             env=android_env())
            log("idle %.0f 秒没人操作，熄屏（唤醒服务照常）" % idle)
            touch_activity()
        except Exception as e:
            log("idle 看门出错 %s: %s" % (type(e).__name__, e))


def set_mode(m):
    if m not in PROMPTS:
        return
    STATE["mode"] = m
    touch_activity()
    push_event({"type": "mode", "mode": m})


def alarm_watch():
    """闹钟到点提醒：每 20 秒轮询一次，到点推事件 + 播报。
    忙时不抢麦克风，等当前对话结束再播（下个轮询周期补上）。"""
    while True:
        time.sleep(20)
        state = {"busy": False}
        try:
            due = __import__("planner").due_alarms()
        except Exception:
            continue
        for a in due[:3]:
            txt = "闹钟时间到，%s" % a.get("text", "提醒")
            log("alarm 到点", txt)
            # 推事件给前端：前端弹卡片并用自己的 TTS 队列播报，
            # 服务端不碰音频，避免和正在进行的对话抢麦克风。
            push_event({"type": "alarm", "text": a.get("text", ""),
                        "answer": txt, "mode": STATE["mode"]})


# ---------------- 录音 ----------------
def read_pcm_all(path):
    with open(path, "rb") as f:
        d = f.read()
    i = d.find(b"data")
    if i >= 0:
        return d[i + 8:]
    # tinycap 被杀时来不及写头，前 44 字节是占位零
    return d[44:] if len(d) > 44 else b""


def record_raw(seconds):
    if os.path.exists(REC_WAKE):
        try:
            os.remove(REC_WAKE)
        except OSError:
            pass
    subprocess.run(["/vendor/bin/tinycap", REC_WAKE, "-D", "0", "-d", "2", "-c", "4",
                    "-r", str(SR), "-b", "16", "-T", str(seconds)],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=seconds + 5)
    try:
        raw = read_pcm_all(REC_WAKE)
    except OSError:
        return None, 0
    if not raw:
        return None, 0
    pcm = array.array("h")
    pcm.frombytes(raw[:len(raw) // 2 * 2])
    return pcm, 4


def _record_once(max_sec, min_sec, silence, thresh, min_after_voice=None):
    """录音到说完自动停。

    min_sec 是「从开始录音算至少要录多久」，唤醒后原来给 2.2s —— 为了等人想问题。
    但这会导致用户张口就说时也要干等满 2.2s。min_after_voice 是「从第一个字算起
    至少录多久」：一旦真的开始说话，就用这个更短的门槛，不再被 min_sec 拖住。
    """
    if os.path.exists(REC):
        try:
            os.remove(REC)
        except OSError:
            pass
    proc = subprocess.Popen(["/vendor/bin/tinycap", REC, "-D", "0", "-d", "2", "-c", "4",
                             "-r", str(SR), "-b", "16", "-T", str(int(max_sec) + 1)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    t0 = time.time()
    seen = 0
    started = False
    voice_t0 = None                    # 第一个字出现的时刻
    last_voice = t0
    first_seen = False
    while time.time() - t0 < max_sec:
        time.sleep(0.06)
        if not first_seen:
            # tinycap 抢不到麦克风时会立刻退出，别在这儿干等 6 秒
            if proc.poll() is not None:
                log("record: tinycap 退出 rc=%s" % proc.returncode)
                return None, 0
            if time.time() - t0 > 0.9 and not os.path.exists(REC):
                log("record: 0.9s 内没生成文件")
                break
        try:
            sz = os.path.getsize(REC)
        except OSError:
            continue
        first_seen = True
        if sz - seen < 4096:
            continue
        try:
            with open(REC, "rb") as f:
                f.seek(seen)
                chunk = f.read(sz - seen)
        except OSError:
            continue
        # 同 record_and_stream_asr：按整帧（2*NCH_REC 字节）消费，否则声道相位会漂移
        n = len(chunk) - (len(chunk) % (2 * NCH_REC))
        if n <= 0:
            continue
        seen += n
        arr = array.array("h")
        arr.frombytes(chunk[:n])
        # 四声道里任一声道有声就算有人说话。原来只取 arr[0::4]（第 0 声道），
        # 实测同一句话有时录 1.7s 有时 3.3s —— 人声落在别的声道时第 0 声道
        # 峰值低，被误判静音提前截断（「告诉我为什么…」只剩「告诉我」）。
        pk = _pk(arr)
        now = time.time()
        if pk > thresh:
            if not started:
                voice_t0 = now
            started = True
            last_voice = now
        elif started:
            # 静音够长；最短时长分两套：从开录算 or 从第一个字算
            quiet_enough = (now - last_voice) > silence
            if min_after_voice is None:
                long_enough = (now - t0) > min_sec
            else:
                long_enough = ((now - voice_t0) > min_after_voice
                               or (now - t0) > min_sec)   # 兜底：始终不超过原上限
            if quiet_enough and long_enough:
                break
    try:
        proc.kill()
        proc.wait(timeout=2)
    except Exception:
        pass
    _wait_file_stable(REC)
    try:
        raw = read_pcm_all(REC)
    except OSError:
        return None, 0
    if not raw:
        return None, 0
    pcm = array.array("h")
    pcm.frombytes(raw[:len(raw) // 2 * 2])
    return pcm, 4


# 静音判停：0.62 太保守，用户说完要白等半秒多才开播。
# 2026-11-22 用真人录音插入 300/400/500ms 句中停顿做回放验证：
#   0.62 / 0.45 都不误切；0.35 在 500ms 停顿处误切（早 2.64s）。
# 所以取 0.45 —— 安全且仍省 0.17s。
# 唤醒后那条路径单独放宽到 0.9（人喊完唤醒词会顿一下），不在这里改。
SILENCE_DEFAULT = 0.45


def record(max_sec=6.0, min_sec=1.0, silence=SILENCE_DEFAULT, thresh=700,
           min_after_voice=None):
    """说完自动停；抢不到麦克风时自动重试一次"""
    for i in range(2):
        pcm, nch = _record_once(max_sec, min_sec, silence, thresh, min_after_voice)
        if pcm:
            return pcm, nch
        log("record 第 %d 次没拿到音频" % (i + 1))
        if i == 0:
            time.sleep(0.45)
    return None, 0


def agc(pcm, target=24000, max_gain=8.0):
    peak = _pk(pcm)
    if peak < 200:
        return pcm
    g = min(max_gain, target / float(peak))
    if g <= 1.02:
        return pcm
    out = array.array("h", [0]) * len(pcm)
    for i, v in enumerate(pcm):
        x = int(v * g)
        out[i] = 32767 if x > 32767 else (-32768 if x < -32768 else x)
    return out


def trim_silence(pcm, thresh=None, margin=int(SR * 0.18)):
    """按底噪自适应裁掉首尾静音

    固定阈值 350 在底噪峰值 450 的机器上等于没裁：整段 7 秒都送进识别，
    又慢又容易把噪音当字。这里先估底噪，再以它 1.8 倍作为人声门限。
    """
    n = len(pcm)
    if n == 0:
        return pcm
    win = int(SR * 0.02)
    peaks = []
    for i in range(0, n - win, win):
        peak = _pk(pcm[i:i + win])
        peaks.append((i, peak))
    if not peaks:
        return pcm
    if thresh is None:
        vals = sorted(p for _, p in peaks)
        floor = vals[int(len(vals) * 0.2)]      # 20 分位当底噪
        thresh = max(380, int(floor * 3.0))
    first, last = 0, n
    for i, peak in peaks:
        if peak > thresh:
            first = max(0, i - margin)
            break
    for i, peak in reversed(peaks):
        if peak > thresh:
            last = min(n, i + win + margin)
            break
    if last - first < int(SR * 0.3):            # 裁过头就退回原样
        return pcm
    return pcm[first:last]


def pick_channel(pcm, nch):
    best, best_rms = 0, -1
    for c in range(nch):
        ch = pcm[c::nch]
        r = (sum(v * v for v in ch[::16]) / max(1, len(ch[::16]))) ** 0.5
        if r > best_rms:
            best, best_rms = c, r
    return pcm[best::nch], best, best_rms


def mix4(pcm, nch):
    """四通道求和平均

    实测同一段真人录音：单通道识别成「和预防与」，四通道平均识别成「肥鱼」。
    各路麦克风的噪声互不相关，叠加后被压掉，人声是相关的会留下来。
    """
    if nch < 2:
        return pcm
    chs = [pcm[c::nch] for c in range(nch)]
    n = min(len(c) for c in chs)
    if nch == 4:
        c0, c1, c2, c3 = (x[:n] for x in chs)
        return array.array("h", [(p + q + r + s) >> 2 for p, q, r, s in zip(c0, c1, c2, c3)])
    if nch == 2:
        c0, c1 = (x[:n] for x in chs)
        return array.array("h", [(p + q) >> 1 for p, q in zip(c0, c1)])
    return array.array("h", [sum(v) // nch for v in zip(*chs)])


def _mix_raw(raw, nch=4):
    """把一段交织的原始字节直接混成单声道数组"""
    a = array.array("h")
    a.frombytes(raw[:len(raw) // (2 * nch) * (2 * nch)])
    return mix4(a, nch)


def finish(pcm, nch):
    mono = mix4(pcm, nch)
    peak = _pk(mono)
    if peak < 300 and nch > 1:
        # 相位抵消等极端情况：退回最响的那一路
        single, best, rms = pick_channel(pcm, nch)
        sp = _pk(single)
        if sp > peak:
            log("  mix 失败(peak=%d)，改用 ch%d peak=%d" % (peak, best, sp))
            mono, peak = single, sp
    try:
        with wave.open(RAW_KEEP, "wb") as o:
            o.setnchannels(1); o.setsampwidth(2); o.setframerate(SR)
            o.writeframes(mono.tobytes())
    except Exception:
        pass
    mono = trim_silence(mono)
    mono = agc(mono)
    peak2 = _pk(mono)
    log("  mix peak=%d -> agc %d, %.2fs" % (peak, peak2, len(mono) / SR))
    return mono, peak


# ---------------- ASR ----------------
def init_asr():
    lib = ctypes.CDLL(LIB)
    for n, r, a in [
        ("vosk_model_new", ctypes.c_void_p, [ctypes.c_char_p]),
        ("vosk_model_free", None, [ctypes.c_void_p]),
        ("vosk_recognizer_new", ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_float]),
        ("vosk_recognizer_free", None, [ctypes.c_void_p]),
        ("vosk_recognizer_reset", None, [ctypes.c_void_p]),
        ("vosk_recognizer_accept_waveform", ctypes.c_int, [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]),
        ("vosk_recognizer_final_result", ctypes.c_char_p, [ctypes.c_void_p]),
        ("vosk_recognizer_partial_result", ctypes.c_char_p, [ctypes.c_void_p]),
    ]:
        f = getattr(lib, n); f.restype = r; f.argtypes = a

    t0 = time.time()
    # Vosk 不再常驻：唤醒主路径走 sherpa，Vosk 只在兜底时用，42MB 模型
    # 白占内存。改为首次真正需要时再加载（见 _ensure_vosk）。
    _asr.update(lib=lib, model=None, rec=None)
    log("ASR lib ready in %.1fs（Vosk 按需加载）" % (time.time() - t0))

    # 常驻对象已全部建好：冻结当前堆，让循环 GC 不再反复扫描它们。
    # 这台设备要常开，冻结后长跑抖动和 GC 停顿都会下降。
    try:
        import gc
        gc.collect()
        gc.freeze()
        log("gc.freeze 完成")
    except Exception:
        pass


def _ensure_vosk():
    """按需加载 Vosk 模型，返回 (lib, model, rec)。只在 sherpa 兜底时触发。"""
    if _asr.get("rec"):
        return _asr["lib"], _asr.get("model"), _asr["rec"]
    lib = _asr["lib"]
    t0 = time.time()
    model = lib.vosk_model_new(MODEL.encode())
    rec = lib.vosk_recognizer_new(model, float(SR))
    _asr.update(model=model, rec=rec)
    log("Vosk 按需加载 %.1fs" % (time.time() - t0))
    return lib, model, rec


def asr_decode(pcm):
    """返回 (文本, 耗时, 置信度)；优先用原生 sherpa-onnx，Vosk 降级兜底"""
    raw = pcm.tobytes() if hasattr(pcm, "tobytes") else bytes(pcm)
    t0 = time.time()

    # 优先走原生 sherpa-onnx ASR（端口 8898）
    try:
        import urllib.request
        req = urllib.request.Request("http://127.0.0.1:8898/asr",
                                     data=raw,
                                     headers={"Content-Type": "application/octet-stream"})
        resp = urllib.request.urlopen(req, timeout=15)
        d = json.loads(resp.read().decode())
        txt = d.get("text", "")
        dt = time.time() - t0
        log("sherpa ASR: '%s' (%.2fs)" % (txt, dt))
        return fix_text(txt), dt, 0.9
    except Exception as e:
        log("sherpa ASR 不可用(%s)，降级 Vosk" % type(e).__name__)

    # 降级：Vosk（按需加载）
    lib, _m, rec = _ensure_vosk()
    CH = 4000
    for i in range(0, len(raw), CH):
        lib.vosk_recognizer_accept_waveform(rec, raw[i:i + CH], min(CH, len(raw) - i))
    d = json.loads(lib.vosk_recognizer_final_result(rec).decode())
    txt = d.get("text", "").replace(" ", "")
    words = d.get("result") or []
    conf = 0.0
    if words:
        conf = sum(float(w.get("conf", 0)) for w in words) / len(words)
    lib.vosk_recognizer_reset(rec)
    return fix_text(txt), time.time() - t0, conf


# ---------------- 流式 ASR（边录边解码） ----------------
#
# v0.86 新增：录音循环中边录边送 PCM 到 Java sherpa 流式端点，
# 实时拿 partial 结果推给前端，说完即出 final。
# 对比旧 asr_decode：录完整段→一次性发送→等 1.2s 解码，
# 流式版本每 100ms 出一个 partial，体感延迟从秒级降到百毫秒级。

import socket as _socket

def stream_asr_connect():
    """连接 Java sherpa 流式端点，返回 socket 或 None。
    请求体不用 chunked encoding：直接发原始 PCM，Connection: close 让 Java 读到 EOF。"""
    try:
        s = _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM)
        s.settimeout(5)
        s.connect(("127.0.0.1", 8898))
        req = ("POST /asr/stream HTTP/1.1\r\n"
               "Host: 127.0.0.1\r\n"
               "Content-Type: application/octet-stream\r\n"
               "Connection: close\r\n\r\n").encode()
        s.sendall(req)
        # 读完响应头
        buf = b""
        while b"\r\n\r\n" not in buf:
            data = s.recv(4096)
            if not data:
                s.close()
                return None
            buf += data
        return s
    except Exception as e:
        log("stream_asr_connect 失败: %s" % type(e).__name__)
        return None


# 流式 ASR 每条连接的残字节缓冲。
# 不能用 sock.xxx 直接挂属性：socket.socket 定义了 __slots__，没有 __dict__，
# 赋值会抛 AttributeError，被 except 吞掉后表现为「一发就 done」，最终结果全丢。
# 这里用 WeakKeyDictionary 按 socket 对象存，连接回收时条目自动消失。
import weakref as _weakref
_stream_bufs = _weakref.WeakKeyDictionary()


def _buf_get(sock):
    try:
        return _stream_bufs.get(sock, b"")
    except TypeError:
        return b""


def _buf_set(sock, buf):
    try:
        _stream_bufs[sock] = buf
    except TypeError:
        pass


def _stream_reader(sock, on_partial, state):
    """后台持续读 Java 的 chunked 响应：partial 实时回调，final 存 state。

    12-11 修复「实时文字消失」：旧实现每发一块就同步等 10ms 的响应，
    而 Java 解码一块（100ms 音频）常超过 10ms，partial 几乎全被超时
    丢弃——实测快发 0 个 partial、慢发（等 0.5s）6 个。收包与发送解耦：
    主循环只管发，本线程持续收，partial 一条不落地回调给前端。
    """
    sock.settimeout(0.05)
    buf = b""
    try:
        while True:
            try:
                data = sock.recv(4096)
            except _socket.timeout:
                continue
            if not data:
                return
            buf += data
            while True:
                if b"\r\n" not in buf:
                    break
                line, rest = buf.split(b"\r\n", 1)
                try:
                    size = int((line.strip() or b"0"), 16)
                except ValueError:
                    buf = rest
                    break
                if size == 0:
                    return
                if len(rest) < size + 2:
                    buf = line + b"\r\n" + rest
                    break
                chunk = rest[:size]
                buf = rest[size + 2:]
                try:
                    d = json.loads(chunk.decode())
                except Exception:
                    continue
                if "partial" in d:
                    if on_partial:
                        on_partial(d["partial"])
                elif "final" in d:
                    state["final"] = d["final"]
                    return
    except Exception:
        pass


def stream_asr_send_chunk(sock, pcm_bytes):
    """发一块原始 PCM（不收响应）。返回 True 表示连接已不可用。"""
    try:
        sock.settimeout(10.0)
        sock.sendall(pcm_bytes)
        return False
    except Exception as e:
        log("stream_asr_send 失败: %s" % type(e).__name__)
        return True


def stream_asr_close(sock):
    """关闭写端让 Java 读到 EOF，读 final 结果。
    shutdown 失败也不中断，继续读 final（adb forward 下 shutdown 会关整个连接）。"""
    try:
        try:
            sock.shutdown(_socket.SHUT_WR)
        except Exception:
            pass  # shutdown 失败，继续读 final
        # 读剩余 chunked 数据直到连接关闭或超时
        # 从残留缓冲接着读：上一块可能只读到半个 chunk，残字节按连接存在 _stream_bufs
        final = ""
        sock.settimeout(5)
        buf = _buf_get(sock) or b""
        while True:
            try:
                data = sock.recv(4096)
                if not data:
                    break
                buf += data
                # 解析 chunked 响应
                while b"\r\n" in buf:
                    line, buf = buf.split(b"\r\n", 1)
                    try:
                        chunk_size = int(line, 16)
                    except ValueError:
                        continue
                    if chunk_size == 0:
                        return final
                    while len(buf) < chunk_size + 2:
                        data = sock.recv(4096)
                        if not data:
                            return final
                        buf += data
                    chunk_data = buf[:chunk_size]
                    buf = buf[chunk_size + 2:]
                    try:
                        d = json.loads(chunk_data.decode())
                        if "final" in d:
                            final = d["final"]
                    except Exception:
                        pass
            except _socket.timeout:
                break
        return final
    except Exception as e:
        log("stream_asr_close 失败: %s" % type(e).__name__)
        return ""
    finally:
        try:
            sock.close()
        except Exception:
            pass


def record_and_stream_asr(max_sec=6.0, min_sec=1.0, silence=SILENCE_DEFAULT,
                          thresh=700, min_after_voice=None, on_partial=None):
    """录音 + 流式 ASR 一体：边录边解码，partial 实时回调，返回 (final_text, pcm, nch)"""
    # 启动 tinycap。统一走 _spawn_tinycap：先等麦克风真空出来，再确认
    # 它真的写出了数据；占不到设备就把 tinycap 自己的报错记进日志。
    proc = _spawn_tinycap(REC, int(max_sec) + 1, tries=3, tag="turn")
    if proc is None:
        log("record+stream: 麦克风始终占不到，本轮放弃")
        return None, array.array("h"), 4
    # 连接流式 ASR
    sock = stream_asr_connect()
    t0 = time.time()
    seen = 0
    started = False
    voice_t0 = None
    last_voice = t0
    first_seen = False
    pcm_all = array.array("h")
    final_text = ""
    last_partial = ""      # 兜底：final 若被截断，用最后一条 partial 里更长的那个
    # 12-11：收包移后台线程。旧实现每块同步等 10ms，Java 解码慢于 10ms 时
    # partial 全丢（实测 0 个），实时文字消失。发送/收包解耦后 partial 逐条到达。
    final_state = {"final": ""}

    def _on_partial(text):
        nonlocal last_partial
        last_partial = text
        if on_partial:
            on_partial(text)

    reader = None
    if sock:
        reader = threading.Thread(
            target=_stream_reader,
            args=(sock, _on_partial, final_state),
            daemon=True)
        reader.start()

    while time.time() - t0 < max_sec:
        time.sleep(0.06)
        if not first_seen:
            if proc.poll() is not None:
                log("record+stream: tinycap 退出 rc=%s" % proc.returncode)
                if sock:
                    try:
                        sock.shutdown(_socket.SHUT_WR)
                    except Exception:
                        pass
                    if reader is not None:
                        reader.join(timeout=3)
                    try:
                        sock.close()
                    except Exception:
                        pass
                return None, array.array("h"), 4
            if time.time() - t0 > 0.9 and not os.path.exists(REC):
                log("record+stream: 0.9s 内没生成文件")
                break
        try:
            sz = os.path.getsize(REC)
        except OSError:
            continue
        first_seen = True
        if sz - seen < 4096:
            continue
        try:
            with open(REC, "rb") as f:
                f.seek(seen)
                chunk = f.read(sz - seen)
        except OSError:
            continue
        # 必须按「整帧」消费：tinycap 录 4 声道 16bit，一帧 8 字节。
        # 若像旧代码那样只截到偶数字节就把 seen 推到 sz，尾部余数被丢掉，
        # 之后每一块的起始都落在帧中间，arr[0::4] 取到的不再是同一个麦克风，
        # 表现为声道串音、越说越识别不准。
        frame = 2 * NCH_REC
        n = len(chunk) - (len(chunk) % frame)
        if n <= 0:
            continue
        seen += n                       # 只前进已消费的整帧字节，余数留到下次
        arr = array.array("h")
        arr.frombytes(chunk[:n])
        pcm_all.extend(arr)
        pk = _pk(arr)
        now = time.time()

        # 流式送 ASR（每 ≥4096 字节 ≈ 32ms 音频送一次）
        # tinycap 用 -c 4 录的是四声道交织 PCM，必须取第 0 声道 arr[0::4]
        # 才能送给 Java sherpa（单声道）。直接送原始字节会四倍膨胀+串音。
        # 12-11：只发不收，partial 由后台 reader 线程回调。
        if sock and len(arr) > 0:
            mono_chunk = arr[0::4].tobytes()
            if stream_asr_send_chunk(sock, mono_chunk):
                sock = None      # 连接不可用，停止送（reader 线程自行退出）

        if pk > thresh:
            if not started:
                voice_t0 = now
            started = True
            last_voice = now
        elif started:
            quiet_enough = (now - last_voice) > silence
            if min_after_voice is None:
                long_enough = (now - t0) > min_sec
            else:
                long_enough = ((now - voice_t0) > min_after_voice
                               or (now - t0) > min_sec)
            if quiet_enough and long_enough:
                break
        # 瓶颈优化（12-06）：唤醒段后台已解出完整问题时立即收工。
        # 原来要等静音判停 + min_sec，实测多花 6~7 秒在录空音。
        # 这里只检查信号，问题有效性由 do_turn 复用时再判定。

    try:
        proc.kill()
        proc.wait(timeout=2)
    except Exception:
        pass
    _wait_file_stable(REC)

    # 收尾：通知 Java 音频已发完（EOF），等后台 reader 拿 final
    # 12-11：旧实现同步读 final；现在 reader 线程已持有连接，
    # shutdown 写端 → Java 补 0.5s 静音冲刷发 final → reader 解析后退出。
    if sock:
        try:
            sock.shutdown(_socket.SHUT_WR)
        except Exception:
            pass
        if reader is not None:
            reader.join(timeout=6)
        final_text = fix_text(final_state.get("final", ""))
        # 兜底：final 明显短于最后一条 partial，说明尾段被吞，取更长的那个
        if len(last_partial) > len(final_text):
            log("stream_asr final 偏短(%d)，改用末条 partial(%d)"
                % (len(final_text), len(last_partial)))
            final_text = fix_text(last_partial)
        log("stream_asr final: '%s'" % final_text)
        try:
            sock.close()
        except Exception:
            pass
    else:
        # Java 端已关闭或连接失败，用结果或降级
        if not final_text and len(pcm_all) > 0:
            mono_all = pcm_all[0::4] if len(pcm_all) >= 4 else pcm_all
            final_text, dt, conf = asr_decode(mono_all)
            final_text = (final_text or "").strip()

    if len(pcm_all) == 0:
        return None, array.array("h"), 4
    return final_text, pcm_all, 4


# ---------------- Paraformer 二次解码 + 标点 ----------------
#
# v0.87：流式 Zipformer CTC 快但精度有限，Paraformer 离线模型更准。
# 流程：流式出 final → 用 PCM 调 Paraformer 重解 → 取更准的结果 → 标点模型加标点

def paraformer_decode(pcm_bytes):
    """用 Paraformer 离线模型重新识别 PCM，返回更准的文本"""
    try:
        import urllib.request
        req = urllib.request.Request("http://127.0.0.1:8898/asr/paraformer",
                                     data=pcm_bytes,
                                     headers={"Content-Type": "application/octet-stream"})
        resp = urllib.request.urlopen(req, timeout=90)
        d = json.loads(resp.read().decode())
        txt = d.get("text", "")
        if txt:
            log("paraformer: '%s'" % txt)
            return txt
    except Exception as e:
        log("paraformer 不可用(%s)" % type(e).__name__)
    return ""


# ---- Paraformer 二次解码：单飞 + 熔断 ----
# 238MB int8 模型在 A35 上加载+解码是几十秒量级，为一个注定超时的结果付费不合理。
# 策略：默认启用，最多等 paraformer_wait_sec（默认 1.5s）；同一时刻只允许一个在跑；
# 连续 2 次超时熔断 10 分钟，期间不再尝试。跑得动就自动保持，跑不动自动退出。
_pf_lock = threading.Lock()
_pf_busy = [False]          # 单飞标志
_pf_timeouts = [0]          # 连续超时计数
_pf_fuse_until = [0.0]      # 熔断截止时间戳


def paraformer_refine(pcm_bytes, ctc_text):
    """返回 Paraformer 文本；不值得/不可能拿到时返回 None（调用方继续用 CTC）。"""
    if not _cfg("asr", "paraformer_enabled", True):
        return None
    wait_sec = float(_cfg("asr", "paraformer_wait_sec", 1.5))
    now = time.time()
    if now < _pf_fuse_until[0]:
        return None                      # 熔断期，直接跳过
    with _pf_lock:
        if _pf_busy[0]:
            return None                  # 上一轮还没跑完，不排队
        _pf_busy[0] = True

    box = [None]
    done = threading.Event()

    def _run():
        try:
            box[0] = paraformer_decode(pcm_bytes)
        except Exception:
            log("paraformer_refine 异常", traceback.format_exc()[-160:])
        finally:
            _pf_busy[0] = False
            done.set()

    threading.Thread(target=_run, daemon=True).start()
    if not done.wait(timeout=wait_sec):
        # 超时：线程继续后台跑，但不再等它。连续超时累计到阈值就熔断
        _pf_timeouts[0] += 1
        if _pf_timeouts[0] >= 2:
            _pf_fuse_until[0] = time.time() + 600
            log("paraformer 连续 %d 次超时，熔断 10 分钟（期间直接用 CTC）"
                % _pf_timeouts[0])
        return None
    # 成功：清零超时计数
    _pf_timeouts[0] = 0
    txt = box[0]
    if txt and len(txt) >= len(ctc_text):
        return txt
    return None


def add_punctuation(text):
    """标点恢复：设备内存不够跑 ONNX 标点模型，用规则-based 简单加标点"""
    import re
    # 简单规则：句末加句号，逗号分隔常见停顿
    # 先把已有的标点去掉
    text = re.sub(r'[，。！？；：、""''（）]', '', text)
    # 按字数和语气词断句
    result = []
    for i, ch in enumerate(text):
        result.append(ch)
        # 语气词后加逗号
        if ch in '呢吗啊呀哦嘛吧啦呢哈哦嗯':
            result.append('，')
        # 句末词后加句号
        if ch in '。！？':
            result.append(ch)
            continue
        # 每 15-20 字加句号（粗略断句）
        if (i + 1) % 18 == 0 and i + 1 < len(text):
            result.append('。')
    # 末尾加句号
    s = ''.join(result)
    if s and s[-1] not in '。！？':
        s += '。'
    return s


def asr_text(rec, mono):
    """唤醒路径用：优先 sherpa，降级 Vosk"""
    raw = mono.tobytes() if hasattr(mono, "tobytes") else bytes(mono)
    try:
        import urllib.request
        req = urllib.request.Request("http://127.0.0.1:8898/asr",
                                     data=raw,
                                     headers={"Content-Type": "application/octet-stream"})
        resp = urllib.request.urlopen(req, timeout=10)
        d = json.loads(resp.read().decode())
        txt = d.get("text", "")
        log("sherpa asr_text: '%s'" % txt)
        return fix_text(txt)
    except Exception as e:
        log("sherpa asr_text 不可用(%s)，降级 Vosk" % type(e).__name__)
    lib, _m, rec = _ensure_vosk()
    CH = 4000
    for i in range(0, len(raw), CH):
        lib.vosk_recognizer_accept_waveform(rec, raw[i:i + CH], min(CH, len(raw) - i))
    txt = json.loads(lib.vosk_recognizer_final_result(rec).decode()).get("text", "").replace(" ", "")
    lib.vosk_recognizer_reset(rec)
    return fix_text(txt)


# ---------------- 唤醒 ----------------
# Vosk 小模型对专有名词很吃力，实测「召唤梁圣」会被听成「就会两胜」，
# 所以按同音字组合做匹配，而不是只认那一个写法。
# 12-07 实测：底噪 250~330 时「肥鱼」被识别成「焚鱼」「炥鱼」，补进近音表。
FEI = "肥飞非费菲贼焚坟氛炥"
YU = "鱼渔余于愉腴育瑜与语雨玉遇宇羽予愚虞娱裕愈"
LIANG = "梁良两量凉亮粮谅"
SHENG = "圣胜生声盛升性兴星姓省"

FISH_PAIRS = tuple(a + b for a in FEI for b in YU)
SAGE_PAIRS = tuple(a + b for a in LIANG for b in SHENG)
# 实测 Vosk 把「切换到梁圣」听成「切换到粮食」（shèng→shí），
# 「食」不在 SHENG 近音表里，导致切人设失效。单独补这个组合。
SAGE_PAIRS += ("粮食", "两食", "凉食")
NAME_WORDS = FISH_PAIRS + SAGE_PAIRS + ("大肥鱼",)

# 「召唤」本身也常被听错，一并容错
SWITCH_WORDS = ("召唤", "切换", "照换", "找换", "就会", "召回", "叫唤")

# 唤醒用「限定词表」识别器：只可能输出这几句，搜索空间从几万词缩到十几句，
# 又省 CPU 又准。[unk] 必须保留，否则随便说句话都会被硬掰成唤醒词。
WAKE_GRAMMAR = json.dumps([
    # 这个中文模型是按「字」切的词表，必须用空格分开写；
    # 实测写成 "肥鱼" 会被判为未登录词整句丢弃，只剩 [unk]。
    "肥 鱼", "肥 鱼 肥 鱼", "大 肥 鱼", "你 好 肥 鱼",
    "梁 圣", "梁 圣 梁 圣", "你 好 梁 圣",
    "召 唤 梁 圣", "召 唤 大 肥 鱼", "切 换 梁 圣", "切 换 大 肥 鱼",
    # 同音写法：小模型分不清 梁/良、圣/性、肥/飞，与其让它只能吐 [unk]，
    # 不如把这些写法也放进词表，识别出来之后再按近音对归并。
    "良 性", "良 圣", "梁 性", "凉 圣", "粮 圣",
    "飞 鱼", "肥 余", "非 鱼", "大 飞 鱼",
    "召 唤 良 性", "召 唤 大 飞 鱼", "切 换 良 性", "切 换 大 飞 鱼",
    "[unk]",
], ensure_ascii=False)
FILLERS = ("你好", "您好", "喂", "嗨", "哎", "嗯", "那个", "在吗", "在不在", "呀", "啊")

# 「梁圣」被通用识别器听成「良性」、「大肥鱼」听成「大飞鱼」是常态，
# 所以名字判定除了精确匹配，还要认「近音字紧挨着出现」这种写法。
_SAGE_HEAD = set("梁良凉粮两亮量谅")
_SAGE_TAIL = set("圣胜生声省性兴星姓升绳盛")
_FISH_HEAD = set("肥飞非肺废费匪")
_FISH_TAIL = set("鱼余于玉雨与语遇育")


def _find_fuzzy_name(t):
    """按近音字对找名字，返回 (名字结束下标, 'fish'|'sage')；找不到返回 (-1, None)"""
    best_i, best_k = -1, None
    for i in range(len(t) - 1):
        a, b = t[i], t[i + 1]
        k = None
        if a in _SAGE_HEAD and b in _SAGE_TAIL:
            k = "sage"
        elif a in _FISH_HEAD and b in _FISH_TAIL:
            k = "fish"
        if k and i + 2 > best_i:
            best_i, best_k = i + 2, k
    return best_i, best_k


def _doubled_fei(t):
    """「肥鱼肥鱼」常被听成「飞飞」「肥肥」：第二音节被吞掉，或听成第一个字。
    只在整句很短时才认（长句里出现「飞飞」多半是别的话）。"""
    for i in range(len(t) - 1):
        if t[i] in FEI and t[i + 1] in FEI:
            return True
    return False


def _name_of(t):
    """先精确、后近音，返回 'fish'/'sage'/None"""
    end, who = _find_name(t)
    if end < 0:
        end, who = _find_fuzzy_name(t)
    if not who and t and len(t) <= 6 and _doubled_fei(t):
        who = "fish"
    return who



def _has_fish(t):
    return any(p in t for p in FISH_PAIRS)


def _has_sage(t):
    return any(p in t for p in SAGE_PAIRS)


def _has_sage_single(t):
    """单字 sage 兜底：只在「切换/召唤」语境里用，避免正常句子误判。
    实测 Vosk 把「切换到梁圣」听成「切换到省」，声母丢了只剩尾字，
    双字组合匹配不上。有明确切换词时，单个「圣/省/胜」只能是梁圣。"""
    return any(c in t for c in _SAGE_TAIL)


def _has_fish_single(t):
    return any(c in t for c in _FISH_TAIL)


def _strip_name(t):
    for w in sorted(NAME_WORDS, key=len, reverse=True):
        t = t.replace(w, "")
    for w in SWITCH_WORDS + FILLERS:
        t = t.replace(w, "")
    return t.strip("，。！？、,.!?~～ 　")


def _find_name(t):
    """找最后一次出现的名字，返回 (名字结束下标, 'fish'|'sage')；找不到返回 (-1, None)

    必须用 rfind：分片结果会把整段话累积在一起，问题永远在唤醒词之后，
    唤醒词之前那些字多半是噪音被识别成的残渣，不能当成问题。
    """
    best_i, best_k = -1, None
    for p in FISH_PAIRS:
        i = t.rfind(p)
        if i >= 0 and i + len(p) > best_i:
            best_i, best_k = i + len(p), "fish"
    for p in SAGE_PAIRS:
        i = t.rfind(p)
        if i >= 0 and i + len(p) > best_i:
            best_i, best_k = i + len(p), "sage"
    return best_i, best_k


def _clean_tail(t):
    for w in SWITCH_WORDS + FILLERS:
        t = t.replace(w, "")
    return t.strip("，。！？、,.!?~～ 　")


# 唤醒一旦成立就置位，让采集循环无条件退出。
# 依赖内层 break 不可靠：实测出现过「事件已推给前端、循环却继续跑到
# 音频结束并返回 False」的情况，表现为亮了又灭、喊了不答。
WAKE_FIRED = [None]

def _push_wake(q):
    # 方案D：唤醒即预热 TTS 连接，异步，不挡住后续录音
    threading.Thread(target=tts_wake_prewarm, daemon=True).start()
    # 一口气把「肥鱼肥鱼，今天天气怎样」说完时，q 里已经带了问题，事件直接带上
    if len(q) >= 4:
        push_event({"type": "wake", "q": q})
        touch_activity()
        wake_screen()
        WAKE_FIRED[0] = ("wake", q)
        return ("wake", q)
    push_event({"type": "wake"})
    # 唤醒成立：立刻把息屏倒计时清零并点屏。
    # 原来只在外层循环拿到结果后才做，一旦外层没及时返回，
    # 30 秒息屏定时器就会在唤醒后几秒把屏幕关掉。
    touch_activity()
    wake_screen()
    WAKE_FIRED[0] = ("wake", "")
    return ("wake", "")


# 严格唤醒白名单（2026-11-24）：
# 实测限定词表会把噪音里凑巧的字序列拼成「你大肥鱼」并误命中，随后把周围人
# 说话（「到后面你的意思是…」）当问题发给大模型。用户明确要求：只有喊
# 「肥鱼肥鱼」「你好梁圣」这种完整唤醒语才拾音。所以对话唤醒只认下面这些
# 明确形式；裸名字、近音碎字一律不算。切人设（召唤/切换）单独走，不拾音。
_STRICT_WAKE = (
    "肥鱼肥鱼", "肥鱼肥余", "费鱼肥鱼",
    "你好肥鱼", "您好肥鱼", "你好大肥鱼", "您好大肥鱼",
    # 12-06 SAPI 回环实测：真人常直接喊「大肥鱼」三字，
    # 旧白名单只认「你好大肥鱼」，导致「大肥鱼进一下买牛奶」被拒。
    # 句首 2 字内的限制仍在，长句提到大肥鱼不会误触发。
    "大肥鱼",
    "你好梁圣", "您好梁圣", "梁圣梁圣", "良圣良圣",
    # 12-15：用户实际喊的唤醒形式「召唤梁圣/召唤大肥鱼」——
    # 「召唤」命中 SWITCH_WORDS 会先走切人设分支，导致切了人设却不唤醒、
    # 主循环空转几十秒、麦克风常红。进白名单后按唤醒处理（同时切人设）。
    "召唤梁圣", "召唤大肥鱼",
)
# 唤醒词专用近音归一：只用在唤醒判定，不碰通用 ASR 输出。
# 真人实测「肥鱼肥鱼」Vosk 会听成「肥育肥鱼」/「肥腴肥鱼」，不归一就唤醒失败。
_WAKE_FIX = (("肥育", "肥鱼"), ("肥雨", "肥鱼"), ("肥语", "肥鱼"),
             ("肥腴", "肥鱼"), ("肥余", "肥鱼"), ("费鱼", "肥鱼"),
             ("良圣", "梁圣"), ("梁胜", "梁圣"), ("凉圣", "梁圣"),
             # 12-15：sherpa 把「肥鱼肥鱼」听成「对肥鱼」（第二个肥鱼丢了），
             # 整句「对肥鱼变形技」匹配不上「肥鱼肥鱼」白名单。
             ("对肥鱼", "肥鱼肥鱼"))


def _strict_wake_hit(t):
    """返回 (是否严格命中, 名字结束下标, 'fish'|'sage')；没命中返回 (False,-1,None)。"""
    best_end, best_who = -1, None
    for w in _STRICT_WAKE:
        i = t.find(w)
        if i < 0:
            continue
        # 误唤醒修复：只认「唤醒词在句首」。环境噪音累积出的
        # 「大你好肥鱼」含「你好肥鱼」但不是真喊，前面有杂字就是噪音。
        # 容忍前导杂字：实测「肥鱼肥鱼」会被识别成「所肥鱼肥鱼」（1 个杂字）
        # 或「飞飞肥鱼肥鱼」（2 个杂字，PC 回环 12-06 实测）。卡死 i==0 会漏真唤醒。
        # 上限 2 个：再长就可能是「我想吃红烧肥鱼」这类正常句子里的名字。
        if i > 2:
            continue
        who = "sage" if ("圣" in w or "良" in w) else "fish"
        if i + len(w) > best_end:
            best_end, best_who = i + len(w), who
    # 短句兜底：ASR 常把「肥鱼肥鱼」压成「飞飞」「所肥鱼」这类 4 字以内的短结果，
    # 白名单对不上但人确实喊了。只认两种：① 两个连续首字（飞飞/肥肥）；
    # ② 前面带杂字的「所肥鱼」（有杂字说明是连续语音被切，不是干净的两个字）。
    # ⚠ 不认裸「肥鱼」两字：那是白名单刻意排除的裸名字，认了会让「肥鱼真好看」
    # 这类短句误唤醒。这条是 12-05 实测发现的误唤醒风险。
    if best_end < 0 and 2 <= len(t) <= 4:
        doubled = _doubled_fei(t)
        # 12-08 恢复：0.85 版本认裸「肥鱼」两字，用户喊「肥鱼肥鱼」常被
        # 识别成单组「肥鱼」。12-05 为防误唤醒去掉后，真人喊不醒明显增多。
        # 权衡：宁可偶发误唤醒，也不能让用户喊不应。
        # 裸「肥鱼」只在 2~3 字认；4 字的「肥鱼真好看」这类短句不认，
        # 避免恢复唤醒率的同时把误唤醒放回来。
        bare_pair = (len(t) <= 3 and "肥鱼" in t)
        noisy_pair = (len(t) >= 3 and "肥鱼" in t
                      and t.find("肥鱼") > 0)
        if doubled or bare_pair or noisy_pair:
            best_end, best_who = len(t), "fish"
    # 12-07 实测：底噪 250~330 时「肥鱼肥鱼今天天气怎么样」被识别成
    # 「飞飞成度天气怎样」——开头双 FEI 字重复但整句很长，原来的双首字
    # 兜底只认 ≤4 字的短句，长句被漏掉。这里补：只看开头两字，长度 ≥4。
    # 正常句子里以「飞飞」开头的极少，误唤醒风险低。
    if best_end < 0 and len(t) >= 4 and t[0] in FEI and t[1] in FEI:
        best_end, best_who = 2, "fish"
    # 12-08 实测「所所飞」「所飞」：唤醒词前被顶出「所」杂字，
    # 原兜底只认 FEI 开头，这里补「所+FEI」的短句模式。
    if best_end < 0 and 2 <= len(t) <= 6:
        _i = 0
        while _i < len(t) and t[_i] == "所":
            _i += 1
        if 0 < _i < len(t) and t[_i] in FEI:
            best_end, best_who = _i + 1, "fish"
    # 12-06 PC 回环实测：「大肥鱼今天天气怎么样」被听成「谁鱼今天天气怎么样」，
    # 「大肥」被吞只剩尾字「鱼」。只认已知误识别前缀（谁鱼/大鱼/肥鱼/飞鱼/费鱼），
    # 且后面必须再跟至少 3 字（问句）。「鱼汤怎么做」「钓鱼去哪儿」不匹配这些
    # 前缀，不会误唤醒。
    # 12-08：前缀兜底要求后面接的是「提问内容」，而非「真好看」这类陈述，
    # 否则「肥鱼真好看」会误唤醒。用疑问/指令特征词筛一遍。
    if best_end < 0 and len(t) >= 5:
        for _p in ("谁鱼", "大鱼", "肥鱼", "飞鱼", "费鱼", "所鱼"):
            if t.startswith(_p) and len(t) - len(_p) >= 3:
                _rest = t[len(_p):]
                if _looks_like_question(_rest):
                    best_end, best_who = len(_p), "fish"
                break
    # 12-07 实测：完整唤醒词被听成首字近音（焚鱼炥鱼），前 2 字落在 FEI+YU。
    # 整句 ≥4 字才认，不足 4 字不认（避免「贼鱼」两字噪声单独误触发）。
    if best_end < 0 and len(t) >= 4 and t[0] in FEI and t[1] in YU:
        # 12-08：后接内容必须是提问/指令，避免「肥鱼真好看」这类闲聊误唤醒
        if _looks_like_question(t[2:]):
            best_end, best_who = 2, "fish"
    return (best_end >= 0), best_end, best_who


# 12-07 实测：底噪 260~300 时，「肥鱼肥鱼，成都明天的天气」整段解码
# 只剩「成都明天的天气」，唤醒词被 ASR 完全跳过，导致判定为「没喊名字」。
# 这类情况问题本身很完整，直接作答比要求重喊更符合用户预期。
# 12-08 误唤醒修复：原词表含「什么」「为什么」「是谁」这类泛词，
# 旁人开会闲聊（如「车点什么意外会不会我们这些进度受影响」）也命中，
# 峰值一大就被当成提问唤醒、点亮屏幕并作答。移除泛词，只保留强查询意图词。
_QUESTION_HINTS = ("天气", "几点", "多少", "多久", "怎样", "怎么样",
                   "如何", "哪里", "哪年", "上映", "价格", "新闻",
                   "行情", "股价", "温度", "气温", "限行", "汇率", "笑话",
                   "明天", "后天", "告诉我", "讲个")


def _looks_like_question(t):
    """没有唤醒词，但整句短且像一条完整查询指令。
    12-08：长度上限 16 字——旁人闲聊多为长句，用户指令都短于 16 字。"""
    if not t or not (4 <= len(t) <= 16):
        return False
    return any(h in t for h in _QUESTION_HINTS)


def classify_wake(t):
    """纯判定（无副作用）：返回 (动作, 人设, 问题)。
    动作: 'mode' 切人设 / 'ask' 唤醒拾音 / 'reject' 不理会。
    handle_wake_text 和 /api/route 都用它，保证自测和线上判定完全一致。
    """
    t2 = (t or "").replace(" ", "")
    if not t2:
        return ("reject", None, "")
    # 只在唤醒判定层做近音归一，不影响通用识别结果
    for a, b in _WAKE_FIX:
        t2 = t2.replace(a, b)

    # 切人设：只在明确的「召唤/切换 + 名字」时才切，不拾音。
    if any(w in t2 for w in SWITCH_WORDS):
        # 12-15：「召唤梁圣/召唤大肥鱼」是唤醒语不是纯切人设——
        # 先查严格白名单，命中就唤醒（handle_wake_text 里顺带切人设）；
        # 不命中才走纯切人设。
        _hit, _end, _who = _strict_wake_hit(t2)
        if _hit:
            return ("ask", _who, "")
        hf, hs = _has_fish(t2), _has_sage(t2)
        # 双字没匹配上时，用单字尾字兜底（Vosk 常把「梁圣」听成单字「省」）
        if not (hf or hs):
            hs, hf = _has_sage_single(t2), _has_fish_single(t2)
        if hf or hs:
            return ("mode", "sage" if (hs and not hf) else "fish", "")
        return ("reject", None, "")

    # 对话唤醒：必须严格白名单命中
    hit, end, who = _strict_wake_hit(t2)
    if not hit:
        return ("reject", None, "")
    return ("ask", who, _clean_tail(t2[end:]))


def handle_wake_text(t):
    """命中返回 ("wake", 问题) / ("mode", 模式)；没命中返回 False"""
    act, who, q = classify_wake(t)
    if act == "reject":
        return False
    if act == "mode":
        set_mode(who)
        # 12-15：mode 路径也要置 WAKE_FIRED，否则主循环不知道该退出，
        # 空转到 max_sec（实测 51~87 秒），麦克风常红、反应迟钝。
        WAKE_FIRED[0] = ("mode", STATE["mode"])
        return ("mode", STATE["mode"])
    # 严格命中即唤醒拾音。若喊的是另一人设且没带问题，顺便切过去（不额外播报）。
    if who == "sage" and STATE["mode"] != "sage" and not q:
        set_mode("sage")
    elif who == "fish" and STATE["mode"] != "fish" and not q:
        set_mode("fish")
    return _push_wake(q)


def _wait_file_stable(path, step=0.02, cap=0.12):
    """等文件大小连续两次读一致，最多 cap 秒。
    tinycap 已被 kill+wait，写端已关闭，通常 20~40ms 就稳定；
    比固定 sleep(0.1) 平均省 50~70ms，且不会读半个文件。"""
    try:
        prev = os.path.getsize(path)
    except OSError:
        return
    waited = 0.0
    while waited < cap:
        time.sleep(step)
        waited += step
        try:
            cur = os.path.getsize(path)
        except OSError:
            return
        if cur == prev:
            return
        prev = cur


def _tinycap_pids():
    """列出当前所有 tinycap 进程号（排除自己）。
    tinycap 打开 /dev/snd/pcmC0D2c 时是独占的，第二个进程会报
    "Device or resource busy" 并立刻退出，但**返回码是 0**，
    只把错误打在 stderr 上。服务把输出重定向到 DEVNULL，
    所以这种情况以前完全看不见，表现为"录到的全是底噪"。"""
    out = []
    try:
        me = os.getpid()
        for d in os.listdir("/proc"):
            if not d.isdigit() or int(d) == me:
                continue
            try:
                with open("/proc/%s/cmdline" % d, "rb") as f:
                    cmd = f.read().decode("utf-8", "replace")
            except OSError:
                continue
            if "tinycap" in cmd:
                out.append(int(d))
    except OSError:
        pass
    return out


def _wait_mic_free(timeout=1.5):
    """等其它 tinycap 退出，确保麦克风真的空出来。返回是否等到了空闲。"""
    t0 = time.time()
    while time.time() - t0 < timeout:
        if not _tinycap_pids():
            return True
        time.sleep(0.05)
    return False


def _spawn_tinycap(path, secs, tries=3, tag=""):
    """启动 tinycap 并确认它真的在录。占不到设备就重试，失败原因记进日志。"""
    for i in range(tries):
        if not _wait_mic_free(1.2):
            log("%s 麦克风仍被占用 pid=%s，继续等" % (tag, _tinycap_pids()))
        try:
            if os.path.exists(path):
                os.remove(path)
        except OSError:
            pass
        proc = subprocess.Popen(
            ["/vendor/bin/tinycap", path, "-D", "0", "-d", "2", "-c", str(NCH_REC),
             "-r", str(SR), "-b", "16", "-T", str(int(secs))],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        t_w = time.time()
        ok = False
        while time.time() - t_w < 0.4:
            if proc.poll() is not None:
                break
            try:
                if os.path.getsize(path) > 44:
                    ok = True
                    break
            except OSError:
                pass
            time.sleep(0.02)
        if ok or proc.poll() is None:
            return proc
        # 失败：把 tinycap 自己的报错读出来，别再瞎猜
        err = b""
        try:
            err = proc.stderr.read(300) or b""
        except Exception:
            pass
        log("%s tinycap 启动失败(第%d次) rc=%s %s"
            % (tag, i + 1, proc.returncode,
               err.decode("utf-8", "replace").strip().replace("\n", " ")[:140]))
        try:
            if os.path.exists(path):
                os.remove(path)
        except OSError:
            pass
        time.sleep(0.35)
    return None


def _pk(seq):
    """峰值 = max(|x|)。用 C 级 max()/min() 替代逐点 abs() 生成器。
    等价性：max(|v|) == max(max(seq), -min(seq))，空序列返回 0。
    实测一段 100ms 四声道音频（6400 样本）从 8~18ms 降到 0.2ms 量级。"""
    if not seq:
        return 0
    hi = max(seq)
    lo = min(seq)
    return hi if hi >= -lo else -lo


def _ch_peaks(raw):
    a = array.array("h")
    a.frombytes(raw)
    return [_pk(a[c::4]) for c in range(4)]


def _mono_arr(raw, ch):
    a = array.array("h")
    a.frombytes(raw)
    return a[ch::4]


def _scale(arr, gain):
    """按倍数放大并限幅到 int16"""
    g = int(gain * 256)
    return array.array("h", (max(-32768, min(32767, (v * g) >> 8)) for v in arr)).tobytes()


def _cap_peak(pcm, cap=26000):
    """输出硬限幅：把一段 int16 PCM 的峰值压到 cap 以下。

    12-10 实测：现有削顶保护只按当前块的 pk 计算，但预卷与累积段
    没有二次校验，软件增益仍能把中等输入推到满幅（峰值 32765、
    RMS 11649、削顶 1.4%），人声被削成方波后 KWS 无法识别。
    这里在写入累积缓冲前再做一道校验，保证不会接近满幅。
    返回 (bytes, 实际缩放系数)，系数<1 表示触发了限幅。
    """
    if not pcm:
        return pcm, 1.0
    a = array.array("h")
    a.frombytes(pcm)
    pk = 0
    for v in a:
        av = v if v >= 0 else -v
        if av > pk:
            pk = av
    if pk <= cap:
        return pcm, 1.0
    return _scale(a, float(cap) / pk), float(cap) / pk


def _wav_hdr(n, ch=4, bits=16):
    ba = ch * bits // 8
    return (b"RIFF" + struct.pack("<I", 36 + n) + b"WAVE" + b"fmt "
            + struct.pack("<IHHIIHH", 16, 1, ch, SR, SR * ba, ba, bits)
            + b"data" + struct.pack("<I", n))


_RING_MAX = SR * 8 * 8        # 最近 8 秒原始 4 声道（唤醒前的话要能捡回来）
_PRE_MAX = SR * 8 * 3         # 选通道前的静音缓存上限


def make_wake_rec(lib, model):
    """唤醒主路径已切 sherpa，Vosk 识别器不再常驻，返回 None 表示按需。
    保留函数签名以免调用方改动。"""
    return None


def _make_wake_rec_unused(lib, model):
    try:
        lib.vosk_recognizer_new_grm.restype = ctypes.c_void_p
        lib.vosk_recognizer_new_grm.argtypes = [ctypes.c_void_p, ctypes.c_float, ctypes.c_char_p]
        rec = lib.vosk_recognizer_new_grm(model, float(SR), WAKE_GRAMMAR.encode())
        if rec:
            # 热身，不然冷启动前几秒不吐分片
            lib.vosk_recognizer_accept_waveform(rec, b"\x00\x00" * SR, SR * 2)
            lib.vosk_recognizer_final_result(rec)
            lib.vosk_recognizer_reset(rec)
            log("wake: 限定词表识别器已启用")
            return rec
    except Exception as e:
        log("wake: new_grm 不可用 %s" % e)
    log("wake: 退回通用识别器")
    rec = lib.vosk_recognizer_new(model, float(SR))
    lib.vosk_recognizer_accept_waveform(rec, b"\x00\x00" * SR, SR * 2)
    lib.vosk_recognizer_final_result(rec)
    lib.vosk_recognizer_reset(rec)
    return rec


def _sherpa_decode_pcm(pcm_bytes):
    """整段单声道 PCM 送 sherpa 识别。返回 (文本, 耗时秒)；失败返回 (None, 0.0)"""
    try:
        import urllib.request
        t0 = time.time()
        req = urllib.request.Request("http://127.0.0.1:8898/asr",
                                     data=pcm_bytes,
                                     headers={"Content-Type": "application/octet-stream"})
        resp = urllib.request.urlopen(req, timeout=15)
        d = json.loads(resp.read().decode())
        return fix_text(d.get("text", "")), time.time() - t0
    except Exception:
        return None, 0.0


def _kws_decode(pcm_bytes):
    """KWS 唤醒词检测：送 Java /kws 端点，返回命中的关键词或 None。
    KWS 专为短关键词设计，比通用 ASR 准得多（「肥鱼肥鱼」不会听成「刚学」）。"""
    try:
        import urllib.request
        t0 = time.time()
        req = urllib.request.Request("http://127.0.0.1:8898/kws",
                                     data=pcm_bytes,
                                     headers={"Content-Type": "application/octet-stream"})
        resp = urllib.request.urlopen(req, timeout=15)
        d = json.loads(resp.read().decode())
        kw = d.get("keyword", "")
        dt = time.time() - t0
        if kw:
            log("kws 命中: '%s' (%.2fs)" % (kw, dt))
            return kw
        return None
    except Exception as e:
        log("kws 不可用(%s)" % type(e).__name__)
        return None


def _decode_wake_tail_async(pcm):
    """后台把唤醒整段用通用模型解一遍，结果投进 WAKE_TAIL。"""
    try:
        full, _dt = _sherpa_decode_pcm(pcm)
        full = (full or "").strip()
        if full:
            WAKE_TAIL["text"] = full
            WAKE_TAIL["at"] = time.time()
            log("wake 后置解码: %r" % full)
    except Exception as e:
        log("wake 后置解码失败 %s" % type(e).__name__)
    finally:
        WAKE_TAIL["pending"] = False


def _kws_try(pcm):
    """先用整段试关键词，没中再单独试开头 2 秒。

    关键词 Spotter 是按短片段训练的，用户一口气说完「肥鱼肥鱼，今天天气怎样」
    时整段四五秒，命中率明显下降；而唤醒词几乎总在开头，单切前 2 秒再试一次
    能捞回不少漏检。
    """
    kw = _kws_decode(pcm)
    if kw:
        return kw
    head = SR * 2 * 2                      # 2 秒 @16k 16bit 单声道
    if len(pcm) > head * 2:
        kw = _kws_decode(pcm[:head])
    return kw


def _decode_wake_segment(pcm, kws_kw):
    """整段解码，返回 (文本, 耗时, 是否 KWS 命中)。

    唤醒段用的是限定词表识别器，它的输出空间只有那几句唤醒语，
    所以「肥鱼肥鱼，今天天气怎么样」这种一口气说完的，问题部分必然被吞。
    KWS 命中后如果整段够长（≥2 秒），再用通用模型跑一遍，把后面的话捞回来。
    """
    if kws_kw:
        txt, dt = kws_kw, 0.0
        if pcm and len(pcm) >= SR * 2:
            full, fdt = _sherpa_decode_pcm(pcm)
            if full and len(full) > len(txt):
                txt, dt = full, fdt
        return txt, dt, True
    txt, dt = _sherpa_decode_pcm(pcm)
    return txt, dt, False


def _vosk_decode_segment(rec, lib, pcm_bytes):
    """sherpa 不可用时 Vosk 整段解码兜底（离线喂入 + final_result）"""
    if rec is None:
        lib, _m, rec = _ensure_vosk()
    try:
        CH = 4000
        for i in range(0, len(pcm_bytes), CH):
            lib.vosk_recognizer_accept_waveform(rec, pcm_bytes[i:i + CH],
                                                min(CH, len(pcm_bytes) - i))
        d = json.loads(lib.vosk_recognizer_final_result(rec).decode())
        lib.vosk_recognizer_reset(rec)
        return fix_text(d.get("text", "").replace(" ", "").replace("[unk]", ""))
    except Exception:
        try:
            lib.vosk_recognizer_reset(rec)
        except Exception:
            pass
        return ""


_gate_decode_lock = threading.Lock()


def _gate_decode_body(pcm, gate_peak, gain_used, fed_gate, ring4):
    """闸关后的整段解码（KWS→sherpa→Vosk 兜底）+ 唤醒判定，跑在后台线程。

    12-11：从主循环移出来。旧实现同步解码要 5~7 秒，主循环停摆期间用户
    说的话被录进文件又被 off 跳文件末尾丢弃，识别率暴跌的元凶。
    解码期间主循环继续采样，这段音频留给下一轮 gate。
    12-14：finally 里统一补 listening_end——命中时不推（走 wake 流程），
    未命中或解码异常都推，否则前端 busy 卡死、麦克风常红。
    """
    woke = False
    try:
        woke = _gate_decode_body_inner(pcm, gate_peak, gain_used, fed_gate, ring4)
    finally:
        _gate_decode_lock.release()
        if not woke:
            push_event({"type": "listening_end"})


def _gate_decode_body_inner(pcm, gate_peak, gain_used, fed_gate, ring4):
    kws_kw = _kws_try(pcm)
    kws_hit = bool(kws_kw)
    if kws_kw:
        # 快路径：只认关键词，立刻唤醒（「叮」不能等）。
        # 整段里若还带着问题，交给后台线程解，别在这儿阻塞。
        txt = kws_kw
        if len(pcm) >= SR * 2:
            WAKE_TAIL["pending"] = True
            threading.Thread(target=_decode_wake_tail_async,
                             args=(pcm,), daemon=True).start()
    else:
        txt, dt = _sherpa_decode_pcm(pcm)
        if txt is None:
            _lib, _m, rec = _ensure_vosk()
            txt = _vosk_decode_segment(rec, _lib, pcm)
            dt = 0.0
    if WAKE_DEBUG:
        log("wake 闸关解码 %r (%.1fs 音频, 峰值%d, 增益%.1f%s)"
            % (txt, fed_gate / float(SR), gate_peak, gain_used,
               ", KWS命中" if kws_hit else ""))
    # 诊断：KWS 未命中且音量够大，就把这段留档。
    if not kws_hit and gate_peak >= 700:
        try:
            _raw4 = b"".join(ring4)
            with open(WAKE_FAIL4, "wb") as _f:
                _f.write(_wav_hdr(len(_raw4), NCH_REC))
                _f.write(_raw4)
        except (OSError, NameError):
            pass
        try:
            with open(WAKE_FAIL, "wb") as _f:
                _f.write(_wav_hdr(len(pcm), 1))
                _f.write(pcm)
            log("wake 未命中段已存 %d 字节 -> %s（峰值 %d, 文本 %r）"
                % (len(pcm), WAKE_FAIL, gate_peak, txt))
        except OSError:
            pass
    # 唤醒词最长 5 字（你好大肥鱼），喊完连问题一起说也就十几字；
    # 超过 40 字必是环境闲聊，不认。门槛按证据强弱分档。
    if txt and 2 <= len(txt) <= 40:
        need = 1200
        if kws_hit:
            need = 400
        elif _name_of(txt):
            # 12-06 PC 回环实测：识别文本明确含唤醒词，但峰值只有 622，
            # 被原 700 门槛拦下。底噪 100~190，500 仍能把噪声挡在外面。
            need = 700
    else:
        need = 10 ** 9
    rr = False
    if gate_peak >= need:
        rr = handle_wake_text(txt)
        # 唤醒词被 ASR 吞掉、但问题完整时直接作答
        if not rr and gate_peak >= 850 and _looks_like_question(txt):
            log("wake 无唤醒词但问题完整，直接作答: %r" % txt)
            rr = _push_wake(txt)
        if rr:
            try:
                raw = b"".join(ring4)
                with open(WAKE_PRE, "wb") as f:
                    f.write(_wav_hdr(len(raw), 4))
                    f.write(raw)
            except OSError:
                pass
    return bool(rr)


def stream_wake(rec, lib, max_sec=20):
    """连续录音 + 能量门控；闸关时整段送 sherpa 识别，命中唤醒词立即返回

    返回 ("wake", 问题) / ("mode", 模式) / False

    2026-12-01 重构：唤醒解码从 Vosk 流式换成 sherpa 整段。
    Vosk 小模型对唤醒词识别率太差（「肥鱼肥鱼」听成「肥育肥鱼」、整句漏检），
    Zipformer CTC 整段解码准得多。门控/增益/预卷逻辑全部保留：
    闸开期间累积「已放增益的单声道 PCM」，闸关（静音 1.6s 或 4s 超时）
    整段交给 sherpa，命中即返回。
    """
    path = WAKE_STREAM
    if os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            pass
    # 唤醒监听同样走 _spawn_tinycap：占不到麦克风会把 tinycap 的原始报错记下来。
    proc = _spawn_tinycap(path, int(max_sec), tries=3, tag="wake")
    if rec is not None:
        lib.vosk_recognizer_reset(rec)
    if proc is None:
        return False
    off = 44          # 跳过 wav 头
    tail = b""        # 不足一帧的残字节
    ring = collections.deque(maxlen=70)   # 最近约 10 秒原始音频，出错时落盘分析
    ch = None
    gain = 1.0
    seg_gain = 1.0        # 本次开闸段内固定的增益（不随块变化，避免振幅台阶）
    result = False
    last_dump = 0.0
    loud_pk = 0       # 近一秒内的响度（缓慢衰减），用来挡住噪音幻觉
    last_voice = time.time()
    # ---- 能量门控 ----
    # 连续把 16k 音频灌进 Vosk，在 4×A35 上要吃掉 0.4 个核；可一间屋里绝大
    # 多数时间根本没人说话，那些静音块解码完全是白烧电。实测底噪峰值 ≤300，
    # 说话峰值 1000~2200，两者差得远，门限卡在 500 很安全。
    WAKE_FIRED[0] = None      # 本次采集开始前清掉上一轮的唤醒标志
    nf = -1.0         # 底噪峰值估计（首块直接取，之后快跟下慢跟上）
    gate = False      # 门控开没开
    flush_pre = False # 开闸那一块要不要先补预卷
    pre = collections.deque(maxlen=5)   # 开闸前预卷（约 0.6 秒原始四声道）
    quiet = 0.0       # 连续安静时长（秒）
    n_block = 0       # 统计：总块数
    n_gate = 0        # 统计：真正送进识别的采样点数
    fed_gate = 0      # 本次开闸喂进去的采样点数
    gate_peak = 0     # 本次开闸期间的最大响度（混音后）
    gate_t0 = 0.0     # 本次开闸起始时刻：限时 4s，防止噪音让闸一直开着拼出唤醒词
    seg = bytearray() # 本次开闸累积的单声道 PCM（含增益），闸关时整段解码
    GATE_FLOOR = WAKE_GATE_FLOOR[0]
    thr = GATE_FLOOR
    # 诊断用：闲置块峰值落在哪个区间，用来校准门限（WAKE_DEBUG 时打印）
    hist = [0, 0, 0, 0, 0]
    mx = 0
    loud_run = 0          # 12-15：连续大声块计数（150ms/块），防单块噪声尖峰误推 listening
    listening_pushed = False  # 本段 listening 是否已推过（防重复推）
    t0 = time.time()
    try:
        while proc.poll() is None:
            # 唤醒成立就立刻收工，不再依赖内层 break：实测出现过事件已发给
            # 前端、循环仍继续跑满整段、最后返回 False 的情况。
            if WAKE_FIRED[0]:
                result = WAKE_FIRED[0]
                break
            # 100ms（原 150ms）：门控峰值已全走 C 级 _pk()，周期缩短的 CPU 增量可忽略，
            # 唤醒响应快约 50ms。
            time.sleep(0.10)
            if STATE["busy"] or not STATE["wake"]:
                break
            if time.time() - t0 > max_sec - 3:
                break
            try:
                with open(path, "rb") as f:
                    f.seek(off)
                    new = f.read()
            except OSError:
                continue
            if not new:
                continue
            off += len(new)
            buf = tail + new
            n = len(buf) - (len(buf) % 8)     # 4 声道 × 2 字节 = 8
            tail, buf = buf[n:], buf[:n]
            if not buf:
                continue
            ring.append(buf)
            n_block += 1
            now = time.time()

            # ---- 廉价门控 ----
            # 只做「四路各取峰谷」：array 切片 + max/min 全在 C 里跑，不用把四路
            # 混成单声道，也不用逐点扫。实测闲置时这一步比旧版省一个数量级。
            if not gate:
                a0 = array.array("h")
                a0.frombytes(buf)
                # 只看每路 1/16 的采样点（相当于 1kHz），够抓人声起头了；
                # 全量 9600 点跑 max/min 每块要多花 8 倍时间，白烧电。
                rpk = 0
                for c in range(4):
                    seg_ = a0[c::16]
                    if not seg_:
                        continue
                    hi = max(seg_)
                    lo = min(seg_)
                    v = hi if hi > -lo else -lo
                    if v > rpk:
                        rpk = v
                # 诊断：记录最近拾音峰值（3 秒窗口自然衰减）
                if rpk > LIVE_PEAK["max"] or time.time() - LIVE_PEAK["at"] > 3:
                    LIVE_PEAK["max"] = rpk
                    LIVE_PEAK["at"] = time.time()
                if nf < 0:
                    # 首块就用它定底噪，但万一开口就是人声（或一声巨响），
                    # 不能把门限永久抬高，否则这一整段唤醒就废了
                    nf = rpk if rpk < GATE_FLOOR else 300.0
                elif rpk < nf:
                    nf += (rpk - nf) * 0.25
                elif rpk < nf * 2.5:
                    nf += (rpk - nf) * 0.02
                thr = GATE_FLOOR if nf * 2.2 < GATE_FLOOR else nf * 2.2
                if WAKE_DEBUG:
                    if rpk > mx:
                        mx = rpk
                    if rpk <= 300:
                        hist[0] += 1
                    elif rpk <= 500:
                        hist[1] += 1
                    elif rpk <= 900:
                        hist[2] += 1
                    elif rpk <= 1500:
                        hist[3] += 1
                    else:
                        hist[4] += 1
                if rpk <= thr or STATE["busy"]:
                    # 12-15：TTS 播放中（busy=True）不回声开闸——音箱自己
                    # 说话时喇叭声音被麦克风拾到（实测峰值 11842），开闸推
                    # listening 变红、解码出空。只存预卷不开闸。
                    pre.append(buf)          # 只存不拼，开闸时一次性 join
                    continue
                gate = True
                quiet = 0.0
                fed_gate = 0
                gate_peak = 0
                seg_gain = None           # 本段增益待定，第一块响度出来后定住
                gate_t0 = now             # 记开闸时刻，下面限时强制关闸
                flush_pre = True          # 等这一块的响度算完再补预卷
                loud_run = 0              # 新一段开闸，重置持续有声计数
                listening_pushed = False   # 新一段，listening 未推
                # 12-10：开闸瞬间就推 listening 事件，让前端立刻点亮麦克风。
                # 原来只在中途判定命中后才推 wake，用户从开口到看见反馈
                # 要等满 开闸→判停→解码→KWS→判定 全链路（实测 14 秒），
                # 表现为「反应迟钝、麦克风红得慢」。命中后仍走原 wake 流程。
                # 12-15：开闸不再立即推 listening——实测单块噪声尖峰（pk 1954）
                # 也会开闸，立即推就「什么都没做图标就红了」。改为闸内检测到
                # 连续 3 块（450ms）持续有声才推：人声持续、噪声尖峰只一两块。
                if WAKE_DEBUG:
                    log("wake 开闸 pk=%d nf=%.0f" % (rpk, nf))

            # ---- 闸开了才做重活：混音、算响度、累积 PCM ----
            arr = _mix_raw(buf, 4)
            if not arr:
                continue
            pk = 0
            for v in arr:
                if v < 0:
                    v = -v
                if v > pk:
                    pk = v
            loud_pk = max(pk, int(loud_pk * 0.85))
            if pk > gate_peak:            # 整句的最大响度，命中判定看它
                gate_peak = pk
            if pk > 350:
                last_voice = now
            # 12-15：listening 改为持续有声才推——连续 3 块（450ms）pk>800
            # 才推 listening，单块噪声尖峰（实测 1954）不再闪红麦克风。
            if gate and not WAKE_FIRED[0]:
                if pk > 800:
                    loud_run += 1
                    if loud_run >= 3 and not listening_pushed:
                        listening_pushed = True
                        push_event({"type": "listening"})
                else:
                    loud_run = 0
            # 增益跟着"近一秒有多响"走。开口第一块必须快攻：慢悠悠地爬的话，
            # 一句「肥鱼」说完增益才到 2.0（17:00 实测），大半句都泡在低电平里。
            # 12-06 实测修正：门槛从 600 降到 300。PC 回环语音峰值只有 582，
            # 旧门槛下 gain 全程停在 1.0，整句低电平导致识别成「于谁于飞」。
            # 底噪实测 100~150，300 仍能区分，不会把静音抬高。
            # 12-07 回归修复：12-06 为兼容 PC 回环（峰值 582）把门槛从 600
            # 降到 300，但现场底噪 230~300 时，300 会把底噪本身也放大 6 倍
            # （300→1800），人声 742 放大后 4452，信噪比反而更差、识别成空。
            # 恢复 600：底噪不放大，人声仍放大，信噪比显著改善。
            if loud_pk > 600:
                target = min(6.0, max(1.0, 24000.0 / loud_pk))
                gain += (target - gain) * (0.6 if flush_pre else 0.25)
            # 段内增益：等出现「像人声」的块再定住，之后整段不再逐块跳变，
            # 免得一句话里振幅台阶式上下（那会明显拖累 KWS 和 CTC）。
            # ⚠ 绝不能在开闸第一块就锁：开闸经常是被噪声尖峰顶开的，
            # 那一块 loud_pk 可能还 ≤600、gain 停在 1.0，一锁就把整句
            # 以 1.0 增益录完（比正常轻约 12dB），识别直接崩成空串。
            if seg_gain is None and loud_pk > 900:
                seg_gain = gain
            g_use = seg_gain if seg_gain is not None else gain
            if pk > 0 and pk * g_use > 31000:
                g_use = 31000.0 / pk
                if seg_gain is not None:
                    seg_gain = g_use       # 定了以后只允许单向下调，防削顶
            if flush_pre:
                flush_pre = False
                if pre:                   # 补预卷，别把字头切掉（用当前增益）
                    pa = _mix_raw(b"".join(pre), 4)
                    pre.clear()
                    pm = _scale(pa, g_use) if g_use > 1.05 else pa.tobytes()
                    pm, _cap_f = _cap_peak(pm)
                    if _cap_f < 1.0 and seg_gain is not None:
                        seg_gain *= _cap_f
                    seg.extend(pm)
                    n_gate += len(pm) // 2
                    fed_gate += len(pm) // 2
            mono = _scale(arr, g_use) if g_use > 1.05 else arr.tobytes()
            mono, _cap_f = _cap_peak(mono)
            if _cap_f < 1.0 and seg_gain is not None:
                seg_gain *= _cap_f
            seg.extend(mono)
            n_gate += len(mono) // 2
            fed_gate += len(mono) // 2

            # 注意这里用的是「开闸门限的一半」。开闸要 800 是为了不被环境噪音
            # 骗开，但闸已经开着的时候还拿 800 当"有没有声音"就太苛刻了：
            # 实测 20% 音量下 TTS/人声念「召唤大肥鱼」，"大肥"峰值 893 刚过线，
            # "鱼"字轻一点就掉到 500 上下，于是被判成静音、0.9 秒后关闸，
            # 结果只认出「召唤大肥」，整句白费。400 这条线只用来续命，不放闸。
            #
            # 误唤醒修复（2026-11-27）：环境持续有声时 pk 一直高于 thr*0.5，
            # 根本不进下面的静音关闸分支，闸能开 30 秒；Vosk 的 partial 跨
            # 30 秒累积「大」→「大你好肥」→「大你好肥鱼」，最后拼出唤醒词
            # 误触发。真人喊唤醒词 <3s，所以开闸满 4s 无条件强制关闸。
            gate_timeout = bool(gate_t0) and (now - gate_t0) > 4.0
            if pk <= thr * 0.5 or gate_timeout:
                quiet += len(arr) / SR
                # 1.2s→1.6s：给判停留足余量，整段解码不需要流式 partial 的
                # 快节奏，但静音判定仍按实测安全值。
                if quiet > 1.6 or gate_timeout:   # 说完 or 超时，关闸整段解码
                    gate = False
                    pcm = bytes(seg)
                    seg.clear()
                    # 12-11 修复「识别率暴跌、反应迟钝」：旧实现在这儿同步跑
                    # KWS(≈2.4s)+sherpa(≈4.7s)，主循环停摆 7 秒，期间用户说的话
                    # 被 tinycap 录进文件，但解码完 off 直接跳到文件末尾——
                    # 解码期间录下的音频全被当「旧数据」丢弃（用户喊的下一句
                    # 就在这里面）。实测「召唤梁圣」连喊三次，前两次话被丢、
                    # 只录到背景人声。解码移后台线程，主循环继续采样，
                    # off 只推进已消费部分，解码期间录下的音频留给下一段。
                    if _gate_decode_lock.acquire(blocking=False):
                        threading.Thread(
                            target=_gate_decode_body,
                            args=(pcm, gate_peak, seg_gain or gain, fed_gate,
                                  list(ring)),
                            daemon=True).start()
                    else:
                        # 上一段还在解码：丢这段，避免并发解码把 Java 打爆。
                        # 12-14：这段推了 listening 却没配对唤醒，必须补
                        # listening_end，否则前端 busy 卡死、麦克风常红。
                        log("wake 闸关：上一段仍在解码，本段丢弃")
                        push_event({"type": "listening_end"})
                    last_dump = 0.0
                    loud_pk = 0
                    if WAKE_DEBUG:
                        log("wake 关闸（解码已转后台）")
                    continue
            else:
                quiet = 0.0
            # 兜底：环境噪音把闸顶开时，靠"太久没变化"清一次
            if now - last_voice > 2.5 and len(seg) > 0:
                gate = False
                # 12-15：兜底关闸也要补 listening_end——开闸时推过 listening
                # 的话不补，前端 busy 卡死、麦克风常红（实测噪声开闸后兜底关闸）。
                if not WAKE_FIRED[0]:
                    push_event({"type": "listening_end"})
                seg.clear()
                try:
                    off = os.path.getsize(path)
                except OSError:
                    pass
                loud_pk = 0
                continue
    finally:
        try:
            proc.kill()
        except Exception:
            pass
        try:
            proc.wait(timeout=2)
        except Exception:
            pass
        if rec is not None:
            lib.vosk_recognizer_reset(rec)
        # 一次唤醒周期结束：把"到底喂了多少音频给识别器"打出来，用来量化门控收益
        try:
            total = n_block * 0.15
            fed = n_gate / float(SR)
            log("wake 收工 %.1fs 音频，实际解码 %.1fs（%.0f%%），结果=%r"
                % (total, fed, (fed / total * 100.0) if total > 0.1 else 0.0, result))
            if WAKE_DEBUG:
                log("  闲置块峰值分布 ≤300:%d ≤500:%d ≤900:%d ≤1500:%d >1500:%d  最大=%d nf=%.0f"
                    % (hist[0], hist[1], hist[2], hist[3], hist[4], mx, nf))
        except Exception:
            pass
    return result


def strip_names(t):
    for w in sorted(NAME_WORDS, key=len, reverse=True):
        t = t.replace(w, "")
    for w in SWITCH_WORDS + FILLERS:
        t = t.replace(w, "")
    # 12-06：唤醒段解码常有叠字噪声（「飞贼鱼」「肥鱼贼鱼」），
    # 精确词表替换清不掉。去掉开头连续的名字近音字（含 NEI 表），
    # 只保留后面的问题部分。限定只清开头，避免动到问题正文。
    while t and (t[0] in FEI or t[0] in YU or t[0] in "大你好"):
        t = t[1:]
    return t.strip("，。！？、,.!?~～ 　")


def decode_file(path, strip=False, tail_sec=0):
    """把一个 wav 文件解码成文本（混音 + 裁静音 + AGC）

    tail_sec>0 时只取文件最后这么多秒。wake_pre.wav 是 60 秒的滚动缓冲，
    整段跑一遍混音要十来秒，用户那边就是「喊完名字、半天没动静」。
    """
    with wave.open(path, "rb") as w:
        nch = w.getnchannels()
        total = w.getnframes()
        start = 0
        if tail_sec and tail_sec > 0:
            keep = int(SR * tail_sec)
            if total > keep:
                start = total - keep
                w.setpos(start)
        a = array.array("h")
        a.frombytes(w.readframes(total - start))
    mono = mix4(a, nch)
    peak = _pk(mono)
    mono = agc(trim_silence(mono))
    txt, dt, conf = asr_decode(mono)
    if strip:
        txt = strip_names(txt)
    return txt, peak, dt, conf


def replay_wake(path, chunk_ms=150):
    """把一段录音按 stream_wake 的算法回放一遍（不需要人说话也能验证唤醒逻辑）

    2026-12-01 与生产路径对齐：能量门控累积整段 PCM，闸关时送 sherpa 整段解码。
    返回识别过程与最终判定，用来确认「唤醒词前的残渣」会不会被误当成问题。
    """
    with wave.open(path, "rb") as w:
        nch = w.getnchannels()
        raw = w.readframes(w.getnframes())
    fr = nch * 2
    step = int(SR * chunk_ms / 1000) * fr
    saved_mode = STATE["mode"]
    with EV_LOCK:
        n0 = len(EVENTS)
    GATE_FLOOR = WAKE_GATE_FLOOR[0]
    nf = -1.0
    thr = GATE_FLOOR
    gate = False
    gate_t0 = 0.0
    quiet = 0.0
    gate_peak = 0
    seg = bytearray()
    gain = 1.0
    loud_pk = 0
    last_voice = 0.0
    result = False
    maxpk = 0
    timeline = []
    i = 0
    for off in range(0, len(raw), step):
        i += 1
        buf = raw[off:off + step]
        buf = buf[:len(buf) - (len(buf) % fr)]
        if not buf:
            break
        t = i * chunk_ms / 1000.0
        arr = _mix_raw(buf, nch) if nch > 1 else array.array("h", buf)
        pk = _pk(arr)
        maxpk = max(maxpk, pk)
        loud_pk = max(pk, int(loud_pk * 0.85))
        if pk > 350:
            last_voice = t
        # ---- 门控（复刻 stream_wake 的廉价门控）----
        if not gate:
            if nf < 0:
                nf = pk if pk < GATE_FLOOR else 300.0
            elif pk < nf:
                nf += (pk - nf) * 0.25
            elif pk < nf * 2.5:
                nf += (pk - nf) * 0.02
            thr = GATE_FLOOR if nf * 2.2 < GATE_FLOOR else nf * 2.2
            if pk <= thr:
                continue
            gate = True
            gate_t0 = t
            quiet = 0.0
            gate_peak = 0
            timeline.append([round(t, 1), "(gate open)", pk])
        if pk > gate_peak:
            gate_peak = pk
        if loud_pk > 600:
            target = min(6.0, max(1.0, 24000.0 / loud_pk))
            gain += (target - gain) * 0.25
        mono = _scale(arr, gain) if gain > 1.05 else arr.tobytes()
        mono, _cap_f = _cap_peak(mono)
        if _cap_f < 1.0:
            gain *= _cap_f
        seg.extend(mono)
        if pk <= thr * 0.5:
            quiet += chunk_ms / 1000.0
        else:
            quiet = 0.0
        gate_timeout = gate and (t - gate_t0) > 4.0
        if quiet > 1.6 or gate_timeout:
            # 闸关：KWS 优先，失败回退 sherpa（与生产一致）
            gate = False
            pcm = bytes(seg)
            seg.clear()
            kws_kw = _kws_try(pcm)
            txt, dt, kws_hit = _decode_wake_segment(pcm, kws_kw)
            timeline.append([round(t, 1), "decode %r (%.2fs)" % (txt, dt)])
            need = 400 if kws_hit else (700 if (txt and _name_of(txt)) else 1200)
            if txt and 2 <= len(txt) <= 40 and gate_peak >= need:
                r = handle_wake_text(txt)
                if r:
                    result = r
                    timeline.append([round(t, 1), "HIT", str(r)])
                    break
            quiet = 0.0
            loud_pk = 0
    # 文件结束时闸还开着（生产里 tinycap 会继续录到静音）：冲刷残余段
    if gate and len(seg) > 0:
        pcm = bytes(seg)
        kws_kw = _kws_try(pcm)
        txt, dt, kws_hit = _decode_wake_segment(pcm, kws_kw)
        timeline.append([round(t, 1), "flush decode %r (%.2fs)" % (txt, dt)])
        need = 400 if kws_hit else (700 if (txt and _name_of(txt)) else 1200)
        if txt and 2 <= len(txt) <= 40 and gate_peak >= need:
            r = handle_wake_text(txt)
            if r:
                result = r
                timeline.append([round(t, 1), "HIT", str(r)])
    # 回放不能影响线上状态：模式和事件都还原
    STATE["mode"] = saved_mode
    with EV_LOCK:
        del EVENTS[n0:]
    return {"result": result, "timeline": timeline[-14:],
            "dbg": {"nch": nch, "bytes": len(raw), "blocks": i,
                    "maxpk": maxpk, "events": len(timeline)}}


def wake_loop():
    lib = _asr["lib"]
    rec = None                 # Vosk 按需加载，唤醒主路径不依赖它
    log("wake loop ready")
    while True:
        try:
            if not STATE["wake"] or STATE["busy"]:
                time.sleep(0.25)
                continue
            if not _lock.acquire(timeout=0.4):
                continue
            t_s = time.time()
            try:
                r = stream_wake(rec, lib)
            finally:
                _lock.release()
            if not r:
                if time.time() - t_s < 1.5:
                    time.sleep(0.8)   # 会话异常地短，避免空转
                continue
            kind, val = r
            # 有人叫它：屏幕若是灭的，先点亮再往下走，不然用户对着黑屏听答案
            touch_activity()
            wake_screen()
            if kind == "mode":
                time.sleep(0.8)       # 刚切完主题，等前端画完再说
                continue
            if val:
                # 一句话里连问题都录进来了，直接作答
                time.sleep(0.35)
                answer_question(val)
            else:
                # 瓶颈优化（12-06）：唤醒段后台解码已带出问题时直接用，
                # 省掉再录一轮 + 再解一遍（实测省 7~10 秒）。
                # strip_names 已能清掉开头叠字噪声（飞贼鱼/肥鱼贼鱼）。
                _tw = time.time()
                while WAKE_TAIL.get("pending") and time.time() - _tw < 6.0:
                    time.sleep(0.1)
                _tail = (WAKE_TAIL.get("text") or "").strip()
                if _tail and (time.time() - (WAKE_TAIL.get("at") or 0)) <= 20:
                    _q2 = strip_names(_tail).strip("，。！？、,.!? ")
                    # 质量门槛：只喊名字时后置解码常吐「谁与」「于谁」这类
                    # 2 字噪声碎片，当问题发出去会得到「你这句话太短」。
                    # 真实问题至少 4 字（「天气怎样」4 字），且不能全是
                    # 名字近音字符（FEI/YU 表）。
                    _all_name_chars = all((c in FEI or c in YU or c in "大你好谁与")
                                          for c in _q2)
                    if len(_q2) >= 4 and not _all_name_chars:
                        log("wake 直接复用后置解码，跳过 turn: %r" % _q2)
                        WAKE_TAIL["text"] = ""
                        time.sleep(0.25)
                        answer_question(_q2)
                        continue
                # 只喊了名字，服务端接着把这句话听完，不再让前端来回跑
                # 等提示音「叮」播完再开录（前端收到事件后立刻响），
                # 顺便等 tinycap 把麦克风彻底放开。
                # 0.55→0.25：实测用户连着说「肥鱼肥鱼，讲个笑话」，
                # 等 0.55s 再录时问题已说完，只捕到尾音「啊」。
                time.sleep(0.25)
                # 唤醒后只喊了名字这一路：
                #   min_sec=2.2 保留作为「一直不说话」时的最长耐心；
                #   但一旦开始说话，min_after_voice=0.5 就让判停立刻生效，
                #   不再让用户说完还要干等满 2.2s。silence 与按钮路径一致用 0.45
                #   （回放验证过 0.45 不误切 500ms 句中停顿）。
                do_turn(max_sec=7.0, min_sec=2.2, silence=SILENCE_DEFAULT,
                        from_wake=True, min_after_voice=0.5)
        except Exception:
            log("wake err", traceback.format_exc()[-300:])
            STATE["busy"] = False
            time.sleep(0.5)


# ---------------- DeepSeek ----------------
# token 用量与余额统计（右下角状态面板用）
# 进程重启归零；余额带缓存，避免每次请求都去查 DeepSeek。
USAGE_FILE = os.path.join(BASE, "usage.json")
USAGE = {"calls": 0, "prompt": 0, "completion": 0, "total": 0,
         "errors": 0, "last_at": 0.0, "started_at": time.time()}
BALANCE = {"value": None, "currency": "CNY", "at": 0.0, "err": ""}
BALANCE_TTL = 300.0          # 余额缓存 5 分钟
LLM_MODEL = _cfg("llm", "model", "deepseek-chat")


def _llm_conf():
    """返回 (key, base_url, chat_path, model, timeout)。控制中心改完即时生效。"""
    c = CFG.get("llm", {})
    key = (c.get("api_key") or "").strip() or load_key()
    base = (c.get("base_url") or "https://api.deepseek.com").rstrip("/")
    path = c.get("chat_path") or "/chat/completions"
    if not path.startswith("/"):
        path = "/" + path
    model = c.get("model") or LLM_MODEL
    timeout = float(c.get("timeout") or 20)
    return key, base, path, model, timeout


def _llm_temperature():
    return (CFG.get("llm", {}).get("temperature_%s" % STATE["mode"])
            or (0.4 if STATE["mode"] == "sage" else 0.7))


def _llm_max_tokens():
    return int(CFG.get("llm", {}).get("max_tokens") or 500)


def apply_config():
    """控制中心保存配置后调用：把磁盘配置热更新到各全局量，无需重启服务。"""
    global CFG, PROMPTS, IDLE_OFF, LLM_MODEL, TTS_CACHE_MAX, TTS_TEXT_MAX
    if not _cfgmod:
        return False
    CFG = _cfgmod.load()
    PROMPTS = {
        "fish": CFG.get("prompts", {}).get("fish", _DFISH),
        "sage": CFG.get("prompts", {}).get("sage", _DSAGE),
    }
    LLM_MODEL = CFG.get("llm", {}).get("model", "deepseek-chat")
    IDLE_OFF = float(CFG.get("ui", {}).get("idle_off_sec", 600))
    TTS_CACHE_MAX = int(CFG.get("tts", {}).get("cache_max", 60))
    TTS_TEXT_MAX = int(CFG.get("tts", {}).get("text_max", 600))
    TTS_VOICE.update({
        "fish": CFG.get("tts", {}).get("voice_fish", TTS_VOICE["fish"]),
        "sage": CFG.get("tts", {}).get("voice_sage", TTS_VOICE["sage"]),
    })
    TTS_TUNE.update({
        "fish": (CFG.get("tts", {}).get("pitch_fish", TTS_TUNE["fish"][0]),
                 CFG.get("tts", {}).get("rate_fish", TTS_TUNE["fish"][1])),
        "sage": (CFG.get("tts", {}).get("pitch_sage", TTS_TUNE["sage"][0]),
                 CFG.get("tts", {}).get("rate_sage", TTS_TUNE["sage"][1])),
    })
    WAKE_GATE_FLOOR[0] = float(CFG.get("asr", {}).get("gate_floor", 800))
    # 行情/天气抓取间隔热更新
    try:
        import market as _mk
        _mk.configure()
    except Exception:
        pass
    _wake_on = bool(CFG.get("scene", {}).get("wake_enabled", True))
    STATE["wake"] = _wake_on
    STATE["wake_off_at"] = 0.0 if _wake_on else time.time()
    touch_activity()
    # 音量（media 是脚本包装，Python 直调 exec 会 ENOEXEC，必须走 sh -c）
    try:
        vol = int(CFG.get("scene", {}).get("volume_music", 8))
        subprocess.run(["/system/bin/sh", "-c",
                       "media volume --stream 3 --set %d" % vol],
                      capture_output=True, env=android_env())
    except Exception:
        pass
    # 亮度（控制中心下拉菜单滑块）
    try:
        apply_brightness()
    except Exception:
        pass
    log("config 已热更新")
    return True


GITHUB_REPO = "pandasoft2026/dafeiyu-smart-speaker"
GH_STARS = {"count": None, "at": 0.0, "err": ""}
GH_STARS_TTL = 1800.0        # star 变化慢，缓存 30 分钟
GH_URL = "https://api.github.com/repos/" + GITHUB_REPO


def get_github_stars(force=False):
    """查项目 GitHub star 数。失败返回上次值或 None，绝不影响对话。"""
    now = time.time()
    if not force and GH_STARS["count"] is not None and now - GH_STARS["at"] < GH_STARS_TTL:
        return dict(GH_STARS)
    try:
        req = Request(GH_URL, headers={"Accept": "application/vnd.github+json",
                                       "User-Agent": "dafeiyu-speaker"})
        with urlopen(req, timeout=8) as r:
            d = json.loads(r.read().decode())
        GH_STARS["count"] = int(d.get("stargazers_count") or 0)
        GH_STARS["err"] = ""
        GH_STARS["at"] = now
    except Exception as e:
        GH_STARS["err"] = type(e).__name__
        if not GH_STARS["at"]:
            GH_STARS["at"] = now
    return dict(GH_STARS)


def _load_usage():
    """从文件恢复累计用量——服务一天会被看门狗拉起几次，不能每次归零。"""
    try:
        with open(USAGE_FILE) as f:
            d = json.load(f)
        for k in ("calls", "prompt", "completion", "total", "errors"):
            USAGE[k] = int(d.get(k) or 0)
        if d.get("started_at"):
            USAGE["started_at"] = float(d["started_at"])
    except Exception:
        pass


def _save_usage():
    try:
        with open(USAGE_FILE, "w") as f:
            json.dump({k: USAGE[k] for k in
                       ("calls", "prompt", "completion", "total", "errors", "started_at")},
                      f)
    except Exception:
        pass


_load_usage()


def _record_usage(usage):
    """把一次 API 返回的 usage 累加进全局计数，并落盘。"""
    if not isinstance(usage, dict):
        return
    try:
        USAGE["calls"] += 1
        USAGE["prompt"] += int(usage.get("prompt_tokens") or 0)
        USAGE["completion"] += int(usage.get("completion_tokens") or 0)
        USAGE["total"] += int(usage.get("total_tokens") or 0)
        USAGE["last_at"] = time.time()
        _save_usage()
    except Exception:
        pass


def get_balance(force=False):
    """查 DeepSeek 账户余额。失败返回上次成功值或 None，绝不影响对话。"""
    now = time.time()
    if not force and BALANCE["value"] is not None and now - BALANCE["at"] < BALANCE_TTL:
        return dict(BALANCE)
    key = load_key()
    if not key:
        BALANCE["err"] = "未配置密钥"
        return dict(BALANCE)
    try:
        req = Request("https://api.deepseek.com/user/balance",
                      headers={"Authorization": "Bearer " + key})
        with urlopen(req, timeout=8) as r:
            d = json.loads(r.read().decode())
        # 返回形如 {"is_available":true,"balance_infos":[{"currency":"CNY","total_balance":"12.34"}]}
        infos = d.get("balance_infos") or []
        if infos:
            BALANCE["value"] = infos[0].get("total_balance")
            BALANCE["currency"] = infos[0].get("currency", "CNY")
        BALANCE["err"] = ""
        BALANCE["at"] = now
    except Exception as e:
        BALANCE["err"] = type(e).__name__
        if not BALANCE["at"]:
            BALANCE["at"] = now       # 失败也设个时间，避免每次都重试拖慢
    return dict(BALANCE)


def load_key():
    try:
        with open(API_KEY_FILE) as f:
            return f.read().strip().splitlines()[0].strip()
    except Exception:
        return ""


def _weather_context():
    """把天气 + 当前时间塞进 system prompt，让「今天天气」「现在几点」都有数据可答。
    天气复用 market.py 缓存（10min）；时间取设备本地时钟，绝不编造。"""
    # 时间：设备可能有 RTC 偏差，但总比大模型「我这儿没时钟」强
    try:
        _now = time.localtime()
        _time_ctx = ("\n\n【当前时间】%d年%d月%d日 %s %02d:%02d。"
                     "问现在几点/今天几号/星期几就按这个答，别说看不到时钟。"
                     % (_now.tm_year, _now.tm_mon, _now.tm_mday,
                        "星期" + "一二三四五六日"[_now.tm_wday],
                        _now.tm_hour, _now.tm_min))
    except Exception:
        _time_ctx = ""
    try:
        import market as _mk
        d = _mk.get_dashboard().get("weather") or {}
        if d.get("temp") is None:
            return _time_ctx
        days = d.get("days") or []
        today = days[0] if days else {}
        forecast = "；".join(
            "%s %s %s~%s°C" % (x.get("day", "?"), x.get("desc", "?"),
                              round(x["lo"]) if x.get("lo") is not None else "?",
                              round(x["hi"]) if x.get("hi") is not None else "?")
            for x in days[:5])
        return (_time_ctx +
                "\n\n【实时信息，回答天气问题时要用到】地点：%s；当前 %s°C %s；"
                "未来五天：%s。这是真实数据，别再说「我看不到天气」，"
                "问哪天就按上面哪天答，别自己编。"
                % (d.get("city", "成都"), round(d["temp"]), d.get("desc", ""),
                   forecast or "暂无"))
    except Exception:
        return _time_ctx


def ask_deepseek(text, history=None):
    key, base, path, model, timeout = _llm_conf()
    if not key:
        return "（还没配置接口密钥）"
    msgs = [{"role": "system", "content": PROMPTS.get(STATE["mode"], PROMPTS["fish"]) + _weather_context()}]
    if history:
        msgs.extend(history[-6:])
    msgs.append({"role": "user", "content": text})
    body = json.dumps({"model": model, "messages": msgs,
                       "temperature": _llm_temperature(),
                       "max_tokens": _llm_max_tokens()}).encode()
    req = Request(base + path, data=body,
                  headers={"Content-Type": "application/json",
                           "Authorization": "Bearer " + key})
    t0 = time.time()
    try:
        # 20 秒够 DeepSeek 正常回一轮了（实测 0.9~2 秒）。原来给 40 秒，
        # 断网或信号差的时候用户要干等半分钟，看着就像死机。
        with urlopen(req, timeout=timeout) as r:
            d = json.loads(r.read().decode())
        _record_usage(d.get("usage"))
        _LLM_LAT["ms"] = round((time.time() - t0) * 1000)   # 供监控面板显示
        ans = d["choices"][0]["message"]["content"].strip()
    except URLError as e:
        ans = "网络好像不太通呢，%s" % e
    except Exception as e:
        ans = "出了点小问题：%s" % e
    log("deepseek %.1fs" % (time.time() - t0))
    return ans


# ---------------- 流式回答：第一句生成完就推给前端开播 ----------------
# 为什么必须做这个：实测非流式拿全文要 0.97s，TTS 全文又要 2.28s，
# 两者串行 = 3.25s，加上 ASR 一共四秒多，用户说完要干等。
# 流式实测首句 0.68s、全文 0.81s：本身只快 0.3s，但首句一出来就能
# 立刻送 TTS，后面几句在它播放期间并行合成 —— 省掉的是整段等待。
#
# 事件协议（前端 poll 消费）：
#   {"type":"heard",  "q": ...}                        听到什么（沿用）
#   {"type":"partial","q":...,"text":...,"idx":0}       逐句，前端立刻播
#   {"type":"turn",   "q":...,"answer":...,"streamed":1} 收尾（只记聊天，不重播）
SENT_END = "。！？；!?;\n"


def _split_stream_sentence(buf, final=False):
    """从累积文本里切出完整句子。返回的 (句子列表, 剩余)。"""
    out = []
    start = 0
    for i, ch in enumerate(buf):
        if ch in SENT_END:
            seg = buf[start:i + 1].strip()
            if seg:
                out.append(seg)
            start = i + 1
    rest = buf[start:]
    if final and rest.strip():
        out.append(rest.strip())
    return out, rest


def ask_deepseek_stream(text, on_sentence=None, history=None):
    """流式调用 DeepSeek。每切出一句回调一次，返回 (全文, 首句耗时, 全文耗时)。

    on_sentence(sentence, idx) 里可以立刻推事件让前端开播。
    失败时回退到非流式 ask_deepseek，保证有答案。
    """
    key, base, path, model, timeout = _llm_conf()
    if not key:
        return "（还没配置接口密钥）", 0.0, 0.0
    msgs = [{"role": "system", "content": PROMPTS.get(STATE["mode"], PROMPTS["fish"]) + _weather_context()}]
    if history:
        msgs.extend(history[-6:])
    msgs.append({"role": "user", "content": text})
    body = json.dumps({"model": model, "messages": msgs,
                       "stream": True,
                       "stream_options": {"include_usage": True},
                       "temperature": _llm_temperature(),
                       "max_tokens": _llm_max_tokens()}).encode()
    req = Request(base + path, data=body,
                  headers={"Content-Type": "application/json",
                           "Authorization": "Bearer " + key})
    t0 = time.time()
    buf = ""
    full = []                 # 另存全文：buf 每切出一句就清空，不能用它当答案
    first_dt = 0.0
    idx = 0
    try:
        with urlopen(req, timeout=timeout) as r:
            for raw in r:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if payload == "[DONE]":
                    break
                try:
                    d = json.loads(payload)
                except Exception:
                    continue
                # usage 在最后一个 chunk 里给，那个 chunk 的 choices 是空的
                if d.get("usage"):
                    _record_usage(d["usage"])
                try:
                    delta = d["choices"][0]["delta"].get("content", "")
                except Exception:
                    continue
                if not delta:
                    continue
                buf += delta
                full.append(delta)
                sents, buf = _split_stream_sentence(buf)
                for s in sents:
                    if first_dt == 0.0:
                        first_dt = time.time() - t0
                        log("deepseek 首句 %.2fs" % first_dt)
                    if on_sentence:
                        try:
                            on_sentence(s, idx)
                        except Exception:
                            log("partial 回调失败", traceback.format_exc()[-160:])
                    idx += 1
        sents, buf = _split_stream_sentence(buf, final=True)
        for s in sents:
            if first_dt == 0.0:
                first_dt = time.time() - t0
            if on_sentence:
                try:
                    on_sentence(s, idx)
                except Exception:
                    pass
            idx += 1
        ans = "".join(full).strip()
        dt = time.time() - t0
        _LLM_LAT["ms"] = round(dt * 1000)   # 供监控面板显示
        log("deepseek 流式 首句 %.2fs 全文 %.2fs" % (first_dt, dt))
        return ans, first_dt, dt
    except Exception as e:
        log("deepseek 流式失败，回退非流式: %s" % e)
        t1 = time.time()
        ans = ask_deepseek(text, history)
        return ans, time.time() - t1, time.time() - t1


def answer_question(q, notify=True):
    # 先把「听到了什么」推回去，等大模型的那几秒界面不至于干等着
    if notify:
        push_event({"type": "heard", "q": q, "streaming": 1})

    # 闹钟/备忘录/日程：本地规则处理，不麻烦大模型，响应也快
    try:
        import planner as _pl
        pr = _pl.handle(q)
        if pr:
            ans = pr.get("answer")
            if ans:
                if notify:
                    push_event({"type": "partial", "q": q, "text": ans,
                                "idx": 0, "mode": STATE["mode"]})
            ev = {"type": "turn", "q": q, "answer": ans or "",
                  "mode": STATE["mode"], "streamed": 1 if ans else 0}
            if pr.get("card"):
                # 只放在 turn 事件里，不要再单独推一个 card 事件：
                # 前端 showTurn 见到 ev.card 就会渲染，独立事件会让它画两遍。
                ev["card"] = pr["card"]
            if notify:
                push_event(ev)
            return ev
    except Exception:
        log("planner 失败", traceback.format_exc()[-160:])

    def emit(sentence, idx):
        if notify:
            push_event({"type": "partial", "q": q, "text": sentence,
                        "idx": idx, "mode": STATE["mode"]})

    ans, first_dt, total_dt = ask_deepseek_stream(q, emit)
    ev = {"type": "turn", "q": q, "answer": ans, "mode": STATE["mode"],
          "streamed": 1}
    if notify:
        push_event(ev)
    return ev


def do_turn(notify=True, max_sec=6.0, min_sec=1.0,
            silence=SILENCE_DEFAULT, from_wake=False, min_after_voice=None):
    """录音 -> 流式识别 -> DeepSeek，一个函数走完

    v0.86：改用 record_and_stream_asr()，边录边解码，partial 实时推前端。
    唤醒后这条路径要放宽 min_sec/silence：人喊完唤醒词通常会顿一下。
    """
    STATE["busy"] = True
    touch_activity()
    rec_t0 = time.time()

    def _on_partial(text):
        """流式 partial：实时推给前端显示"""
        if notify:
            push_event({"type": "asr_partial", "text": text})

    try:
        with _lock:
            txt, pcm, nch = record_and_stream_asr(
                max_sec, min_sec=min_sec, silence=silence,
                min_after_voice=min_after_voice, on_partial=_on_partial)
        rec_dt = time.time() - rec_t0
        # 防御：万一 pcm 不是音频数组（历史上有过返回 0 的分支），
        # 直接当空处理，别让 len(pcm) 把整轮对话打断成「没反应」
        if not isinstance(pcm, array.array):
            pcm = array.array("h")
        if txt is None and len(pcm) == 0:
            log("turn: record+stream failed")
            ev = {"type": "turn", "q": "", "answer": "", "err": "record failed"}
            if notify:
                push_event(ev)
            return ev
        # 诊断：录音落盘。默认关闭——每轮 917KB 写闪存，只在排查识别时开。
        if pcm and len(pcm) > 0:
            peak = _pk(pcm)
            if _cfg("debug", "save_turn_audio", False):
                try:
                    with open(os.path.join(BASE, "turn_last.wav"), "wb") as _f:
                        _f.write(_wav_hdr(len(pcm) * 2, 1))
                        _f.write(pcm.tobytes())
                except OSError:
                    pass
            log("turn 录音+流式 %.2fs silence=%.2f peak=%d -> %r"
                % (rec_dt, silence, peak, txt))
        else:
            log("turn: 没拿到音频")
            txt = ""

        txt = (txt or "").strip()

        # Paraformer 二次解码：流式 CTC 快但精度有限，用完整 PCM 重解一遍
        # pcm 是四声道交织，必须取第 0 声道 arr[0::4] 送 Paraformer（单声道）
        # 单飞 + 熔断 + 最多等 1.5s（见 paraformer_refine），不再无条件等 3s
        if pcm and len(pcm) > 0 and len(txt) >= 2:
            mono_pcm = pcm[0::4].tobytes() if len(pcm) >= 4 else pcm.tobytes()
            pf_txt = paraformer_refine(mono_pcm, txt)
            if pf_txt:
                txt = pf_txt.strip()
                log("turn Paraformer 采纳: %r" % txt)

        # 标点恢复
        if len(txt) >= 4:
            txt = add_punctuation(txt)

        # 唤醒后没说话（或者只憋出一个字）：很可能是先把问题说了、没反应才补喊
        # 名字，把唤醒前 8 秒的音频也解一遍，捡回来当问题。
        #
        # 但这招只在「语音唤醒」这条路上成立。点按钮进来的这一路，WAKE_PRE 里装的
        # 是上一轮遗留的环境音，硬喂给大模型就会出现「用户没说话，它却自问自答」：
        # 实测解开一句 conf=0.00 的「哇我是放松一点」，还真发给了 DeepSeek。
        # 所以既要限定来源，也要置信度/时长/响度同时像句人话才采纳。
        # 唤醒段的后置解码：用户一口气说完「肥鱼肥鱼，今天天气怎样」时，
        # 唤醒段里其实已经带着问题，但限定词表识别器只吐得出唤醒词。
        # 后台线程解完会写进 WAKE_TAIL，这里等它几秒，拿到就把问题补上。
        # 比原来同步解 10 秒的 WAKE_PRE 快得多，也不会让「叮」变慢。
        if from_wake and len(txt) < 2 and WAKE_TAIL.get("pending"):
            t_w = time.time()
            while WAKE_TAIL.get("pending") and time.time() - t_w < 4.0:
                time.sleep(0.1)
        if from_wake and len(txt) < 2:
            tail = WAKE_TAIL.get("text") or ""
            fresh = (time.time() - (WAKE_TAIL.get("at") or 0)) <= 20
            if tail and fresh:
                _act, _who, _q = classify_wake(tail)
                # 去掉残留的唤醒词再判断：'肥鱼肥鱼肥鱼肥鱼' 这种解出来
                # 全是名字，不能当问题发给大模型，否则它会自问自答。
                _q2 = strip_names(_q or "").strip("，。！？、,.!? ")
                if _act == "ask" and len(_q2) >= 2:
                    txt = _q2
                    log("turn 采用唤醒段后置解码的问题: %r" % txt)
                else:
                    log("turn 后置解码无可取问题: %r" % tail)
            else:
                log("turn 后置解码无结果，按没听清处理")

        if len(txt) < 2:
            # 短结果兜底重试（2026-11-27）：实测 112 条 turn 里 27 条(24%)是
            # ≤2字残句，多为「唤醒后说话时序」导致第一遍只捕到尾音。
            # 再录一次（用户常会补说/重复），仍不行才放弃。
            if from_wake:
                log("turn 短结果 %r，重试一次" % txt)
                try:
                    with _lock:
                        raw2, nch2 = record(3.5, min_sec=1.2, silence=0.5,
                                            min_after_voice=0.8)
                    if raw2:
                        pcm2, peak2 = finish(raw2, nch2)
                        if peak2 >= 700:
                            txt2, dt2, conf2 = asr_decode(pcm2)
                            txt2 = (txt2 or "").strip()
                            log("turn 重试 -> %r peak=%d (%.2fs)" % (txt2, peak2, dt2))
                            if len(txt2) > len(txt):
                                txt = txt2
                except Exception:
                    log("turn 重试失败", traceback.format_exc()[-160:])
        if len(txt) < 2:
            ev = {"type": "turn", "q": "", "answer": ""}
            if notify:
                push_event(ev)
            return ev
        # 短句里带切换词、或者整句基本就是个名字，就直接切人设，不用麻烦大模型。
        # 注意这里必须走近音匹配：实测用户说「召唤梁圣」，通用识别器吐的是
        # 「召唤良性」，精确匹配对不上，那句话就被当成问题发给 DeepSeek 了。
        if len(txt) <= 12:
            who = _name_of(txt)
            # 单字尾字兜底：只对「切换/召唤」语境生效，避免误判普通句子
            if not who and any(w in txt for w in SWITCH_WORDS):
                hs, hf = _has_sage_single(txt), _has_fish_single(txt)
                if hs and not hf:
                    who = "sage"
                elif hf and not hs:
                    who = "fish"
            # 真·切人设必须带「召唤/切换」这类词。只是又叫了一声名字
            # （如唤醒后又补喊一句「肥鱼肥鱼」）不能静默切人设——那样用户
            # 什么都听不到，会以为它没反应。这种情况给一句应答。
            if who and any(w in txt for w in SWITCH_WORDS):
                set_mode(who)
                return {"type": "mode", "mode": who}
            if who and len(txt) <= 6:
                log("turn 只喊了名字没提问题，给一句应答")
                return answer_question("（用户又叫了一声你的名字，没有提问题）", notify)
        return answer_question(txt, notify)
    except Exception:
        log("turn err", traceback.format_exc()[-300:])
        ev = {"type": "turn", "q": "", "answer": "", "err": "internal"}
        if notify:
            push_event(ev)
        return ev
    finally:
        STATE["busy"] = False


# ---------------- HTTP ----------------
class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        # 不用长连接：WebView 复用 keep-alive 连接时偶发请求丢失，
        # 表现就是 fetch 永不返回、界面卡在「让我想想」。
        self.send_header("Connection", "close")
        self.close_connection = True
        self.end_headers()
        try:
            self.wfile.write(b)
        except Exception:
            pass

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        if self.path.startswith("/control") or self.path.startswith("/admin"):
            # PC 浏览器访问的控制中心页面
            try:
                with open(os.path.join(BASE, "control_center.html"), "rb") as f:
                    data = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(data)
            except Exception as e:
                self._send({"err": "no control page: %s" % e}, 404)
            return
        if self.path.startswith("/api/volume"):
            # 真实音量（按键调过的话配置文件不知道，必须问系统）。
            # media 是脚本包装，Python 直调 exec 会 ENOEXEC，必须走 sh -c。
            try:
                p = subprocess.run(["/system/bin/sh", "-c",
                                   "media volume --stream 3 --get"],
                                  capture_output=True, text=True, timeout=5,
                                  env=android_env())
                m = re.search(r"volume is (\d+)", p.stdout)
                self._send({"volume": int(m.group(1)) if m else None})
            except Exception as e:
                self._send({"err": str(e)}, 500)
            return
        if self.path.startswith("/api/config"):
            c = _cfgmod.load() if _cfgmod else {}
            _mkt_ttl = 5.0
            try:
                import market as _mk
                _mkt_ttl = _mk.MARKET_TTL
            except Exception:
                pass
            c["_runtime"] = {"mode": STATE["mode"], "wake": STATE["wake"],
                             "auto_off": STATE["auto_off"],
                             "gate": WAKE_GATE_FLOOR[0], "idle_off": IDLE_OFF,
                             "model": LLM_MODEL, "tts_voice": dict(TTS_VOICE),
                             "tts_tune": {k: list(v) for k, v in TTS_TUNE.items()},
                             "asr": "sherpa-onnx Zipformer CTC（本地）",
                             "wake_words": list(_STRICT_WAKE),
                             "market_ttl": _mkt_ttl}
            return self._send(c)
        if self.path.startswith("/api/tts"):
            # 本地合成，直接吐 mp3。参数和 PC 上的 tts_server 完全一致，
            # 前端只要把基址从 :8900/tts 改到 :8899/api/tts 就行。
            q = {}
            if "?" in self.path:
                for kv in self.path.split("?", 1)[1].split("&"):
                    if "=" in kv:
                        k, v = kv.split("=", 1)
                        q[k] = unquote(v)
            try:
                pitch = int(q["pitch"]) if "pitch" in q else None
                rate = int(q["rate"]) if "rate" in q else None
            except ValueError:
                pitch = rate = None
            try:
                data = tts_get(q.get("text", ""), q.get("voice", ""), pitch, rate)
            except Exception as e:
                return self._send({"err": "tts %s" % e}, 502)
            if not data:
                return self._send({"err": "empty text"}, 400)
            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.close_connection = True
            self.end_headers()
            try:
                self.wfile.write(data)
            except Exception:
                pass
            return
        if self.path.startswith("/api/wav"):
            # 临时调试用：把正在用的 wav 回给前端，方便用扬声器放一段话做端到端自测。
            # 录音都挪到 /dev（tmpfs）了，所以 BASE 和 SCRATCH 两处都找。
            name = self.path.split("name=", 1)[-1].split("&")[0] if "name=" in self.path else ""
            base = os.path.basename(name or "")
            fp = ""
            for d in (SCRATCH, BASE):
                cand = os.path.join(d, base)
                if name and os.path.isfile(cand):
                    fp = cand
                    break
            if name and fp and fp.endswith(".wav"):
                try:
                    with open(fp, "rb") as f:
                        data = f.read()
                    self.send_response(200)
                    self.send_header("Content-Type", "audio/wav")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                except Exception:
                    pass
            return self._send({"err": "no such wav"}, 404)
        if self.path.startswith("/health"):
            return self._send({"ok": True, "asr": bool(_asr), "mode": STATE["mode"],
                               "wake": STATE["wake"], "busy": STATE["busy"],
                               "build": BUILD, "tts": dict(_tts_stat)})
        if self.path.startswith("/api/stats"):
            # 右下角状态面板：token 用量 + 余额 + 当前模型。
            # 余额查询有 5 分钟缓存；force=1 可强制刷新。
            force = "force=1" in self.path
            bal = get_balance(force=force)
            up = dict(USAGE)
            up["uptime"] = round(time.time() - USAGE["started_at"], 0)
            # 不估算费用：DeepSeek 按时段/模型调价，估算数字只会误导。
            # 真实余额走 /user/balance，那个才准。
            return self._send({"usage": up, "balance": bal, "model": LLM_MODEL,
                               "github": {"repo": GITHUB_REPO,
                                          "stars": get_github_stars(force=force)},
                               "build": BUILD})
        if self.path.startswith("/api/monitor"):
            # 左下角监控窗格：存储/内存/CPU/电量。2 秒一次，开销要小。
            try:
                return self._send(_system_monitor())
            except Exception as e:
                return self._send({"err": "%s: %s" % (type(e).__name__, e)})
        if self.path.startswith("/api/peak"):
            # 诊断：最近 3 秒拾音峰值 + 当前开闸门限，用来对齐 PC 回环电平
            return self._send({"peak": LIVE_PEAK["max"],
                               "age": round(time.time() - LIVE_PEAK["at"], 2),
                               "gate": WAKE_GATE_FLOOR[0]})
        if self.path.startswith("/api/dashboard"):
            # 顶栏行情天气条。取不到的数据返回 null，前端显示「—」，绝不编造。
            try:
                import market as _mk
                force = "force=1" in self.path
                return self._send(_mk.get_dashboard(force=force))
            except Exception as e:
                return self._send({"err": "%s: %s" % (type(e).__name__, e),
                                   "market": [], "weather": {}}, 502)
        if self.path.startswith("/api/idle"):
            # 自测用：看息屏倒计时还剩多久
            return self._send({"idle_off": IDLE_OFF,
                               "age": round(time.time() - _last_act, 1),
                               "screen_on": screen_on()})
        if self.path.startswith("/api/events"):
            # 长轮询：没事件就挂着等（最多 20s）。原来界面 250ms 拉一次，
            # 一天要几万个空请求，光线程建销就吃掉半个核的几个点。
            wait = 0.0
            if "?" in self.path:
                for kv in self.path.split("?", 1)[1].split("&"):
                    if kv.startswith("wait="):
                        try:
                            wait = min(25.0, max(0.0, float(kv[5:])))
                        except ValueError:
                            pass
            dl = time.time() + wait
            with EV_LOCK:
                ev = EVENTS[:]
                EVENTS.clear()
                while not ev and wait > 0:
                    left = dl - time.time()
                    if left <= 0:
                        break
                    EV_LOCK.wait(left)
                    ev = EVENTS[:]
                    EVENTS.clear()
            return self._send({"events": ev, "mode": STATE["mode"],
                               "ui": CFG.get("ui", {})})
        self._send({"err": "not found"}, 404)

    def do_POST(self):
        global IDLE_OFF
        try:
            n = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(n).decode() or "{}") if n else {}
            except (UnicodeDecodeError, json.JSONDecodeError):
                body = {}
            p = self.path

            if p.startswith("/api/config/save"):
                # 控制中心保存：局部更新配置 + 热更新
                if not _cfgmod:
                    return self._send({"err": "settings module missing"}, 500)
                _cfgmod.patch(body)
                apply_config()
                return self._send({"ok": True, "cfg": _cfgmod.load()})
            if p.startswith("/api/config/reset"):
                if not _cfgmod:
                    return self._send({"err": "settings module missing"}, 500)
                _cfgmod.reset()
                apply_config()
                return self._send({"ok": True, "cfg": _cfgmod.load()})
            if p.startswith("/api/config/apply"):
                # 只热更新，不改磁盘（用于外部改了 config.json 后刷新）
                apply_config()
                return self._send({"ok": True})

            if p.startswith("/api/tts/voices"):
                # 可选音色清单 + 当前值，供控制中心下拉框
                voices = [
                    ("zh-CN-XiaoxiaoNeural", "晓晓 · 女声 · 温柔"),
                    ("zh-CN-XiaoyiNeural", "晓伊 · 女声 · 活泼"),
                    ("zh-CN-YunxiNeural", "云希 · 男声 · 阳光"),
                    ("zh-CN-YunjianNeural", "云健 · 男声 · 浑厚霸气"),
                    ("zh-CN-YunyangNeural", "云扬 · 男声 · 新闻播报"),
                    ("zh-CN-liaoning-XiaobeiNeural", "晓北 · 女声 · 东北话"),
                    ("zh-CN-shaanxi-XiaoniNeural", "晓妮 · 女声 · 陕西话"),
                ]
                return self._send({"voices": [{"id": i, "name": n} for i, n in voices],
                                   "current": dict(TTS_VOICE)})

            if p.startswith("/api/llm/test"):
                # 连通性测试：用当前配置发一句最简请求
                key, base, path, model, timeout = _llm_conf()
                if not key:
                    return self._send({"ok": False, "err": "未配置密钥"})
                try:
                    body = json.dumps({"model": model,
                                       "messages": [{"role": "user", "content": "回复“OK”两个字"}],
                                       "max_tokens": 10}).encode()
                    req = Request(base + path, data=body,
                                  headers={"Content-Type": "application/json",
                                           "Authorization": "Bearer " + key})
                    t0 = time.time()
                    with urlopen(req, timeout=min(timeout, 15)) as r:
                        d = json.loads(r.read().decode())
                    ans = d["choices"][0]["message"]["content"].strip()
                    return self._send({"ok": True, "model": model, "answer": ans,
                                       "sec": round(time.time() - t0, 2)})
                except Exception as e:
                    return self._send({"ok": False, "err": "%s: %s" % (type(e).__name__, e)})

            if p.startswith("/api/peak"):
                # 诊断旋钮：临时调开闸门限（PC 回环测试用）。传 0 恢复默认 800。
                v = float(body.get("gate", 0))
                WAKE_GATE_FLOOR[0] = v if v > 0 else 800.0
                return self._send({"ok": True, "gate": WAKE_GATE_FLOOR[0]})
            if p.startswith("/api/mode"):
                set_mode(body.get("mode", "fish"))
                return self._send({"ok": True, "mode": STATE["mode"]})

            if p.startswith("/api/route"):
                # 自测用：把一段「识别结果」喂进唤醒判定，看真实会怎么分流。
                # 必须与线上 handle_wake_text 用同一个 classify_wake，否则自测会骗人。
                t = (body.get("text") or "").strip()
                act, who, q = classify_wake(t)
                return self._send({"text": t, "name": who, "action": act,
                                   "q": q, "wake": act == "ask"})

            if p.startswith("/api/activity"):
                # 界面点了/按了键就报一声，用来把息屏倒计时清零
                touch_activity()
                return self._send({"ok": True})

            if p.startswith("/api/screen"):
                # 下拉菜单按钮：手动熄屏/亮屏 + 开关自动息屏
                act = body.get("action", "")
                if act == "off":
                    subprocess.Popen(["/system/bin/sh", "-c", "input keyevent 26"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 env=android_env())
                    log("screen: 手动熄屏")
                    return self._send({"ok": True, "screen_on": False})
                if act == "on":
                    subprocess.Popen(["/system/bin/sh", "-c",
                                   "input keyevent 26; sleep 0.45; input keyevent 224; sleep 0.45; "
                                   "am start -n com.dafeiyu.home/.MainActivity"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   env=android_env())
                    log("screen: 手动亮屏")
                    return self._send({"ok": True, "screen_on": True})
                if act == "auto_off":
                    STATE["auto_off"] = bool(body.get("enabled", True))
                    # 支持自定义息屏时长（秒），0=永不
                    sec = body.get("idle_sec")
                    if sec is not None:
                        IDLE_OFF = float(sec) if float(sec) > 0 else 999999.0
                    # 落盘：原来只改内存，重启就回默认 600 秒，
                    # 用户看到的就是「选了 30 秒，过一会儿又不熄了」。
                    try:
                        import settings as _st
                        _c = _st.load()
                        _c.setdefault("ui", {})
                        _c["ui"]["auto_off"] = STATE["auto_off"]
                        if sec is not None:
                            _c["ui"]["idle_off_sec"] = int(float(sec))
                        _c = _st.save(_c)
                        CFG["ui"] = _c.get("ui", CFG.get("ui", {}))
                    except Exception as _e:
                        log("screen: 保存息屏设置失败 %s" % type(_e).__name__)
                    log("screen: 自动息屏 %s, idle=%ss" % (
                        "开" if STATE["auto_off"] else "关", IDLE_OFF))
                    return self._send({"ok": True, "auto_off": STATE["auto_off"],
                                     "idle_off": IDLE_OFF,
                                     "saved_sec": int(float(sec)) if sec is not None else None})
                return self._send({"err": "unknown action"})

            if p.startswith("/api/idle"):
                # 自测用：把息屏阈值临时改小（秒），传 0 恢复 10 分钟
                v = float(body.get("sec", 0))
                IDLE_OFF = v if v > 0 else 600.0
                touch_activity()
                return self._send({"ok": True, "idle_off": IDLE_OFF,
                                   "screen_on": screen_on()})

            if p.startswith("/api/wake"):
                on = bool(body.get("active", True))
                STATE["wake"] = on
                STATE["wake_off_at"] = 0.0 if on else time.time()
                return self._send({"ok": True, "wake": STATE["wake"]})

            if p.startswith("/api/grm"):
                # 试自定义词表，看这台设备的模型认哪种写法
                g = body.get("grammar") or []
                path = body.get("path") or os.path.join(BASE, "keep_user1.wav")
                lib = _asr["lib"]
                rec = None
                try:
                    lib.vosk_recognizer_new_grm.restype = ctypes.c_void_p
                    lib.vosk_recognizer_new_grm.argtypes = [ctypes.c_void_p, ctypes.c_float,
                                                            ctypes.c_char_p]
                    rec = lib.vosk_recognizer_new_grm(_asr["model"], float(SR),
                                                      json.dumps(g, ensure_ascii=False).encode())
                    if not rec:
                        return self._send({"err": "new_grm 返回空"})
                    with wave.open(path, "rb") as w:
                        nch = w.getnchannels()
                        a = array.array("h")
                        a.frombytes(w.readframes(w.getnframes()))
                    mono = mix4(a, nch) if nch > 1 else a
                    raw = agc(trim_silence(mono)).tobytes()
                    parts, fin = [], ""
                    for i in range(0, len(raw), 8000):
                        lib.vosk_recognizer_accept_waveform(rec, raw[i:i + 8000],
                                                            min(8000, len(raw) - i))
                        pt = json.loads(lib.vosk_recognizer_partial_result(rec).decode()).get("partial", "")
                        if pt:
                            parts.append(pt)
                    fin = json.loads(lib.vosk_recognizer_final_result(rec).decode()).get("text", "")
                    lib.vosk_recognizer_free(rec)
                    rec = None
                    return self._send({"grammar": g, "partials": parts[-6:], "final": fin})
                except Exception as e:
                    return self._send({"err": "%s: %s" % (type(e).__name__, e)})
                finally:
                    if rec:
                        try:
                            lib.vosk_recognizer_free(rec)
                        except Exception:
                            pass

            if p.startswith("/api/replay"):
                path = body.get("path") or WAKE_LAST
                try:
                    return self._send(replay_wake(path))
                except Exception as e:
                    return self._send({"err": "%s: %s" % (type(e).__name__, e)})

            if p.startswith("/api/selftest"):
                # 走和生产完全一样的流程：混音 -> 按底噪裁静音 -> AGC -> 识别
                path = body.get("path") or os.path.join(BASE, "t_wake.wav")
                try:
                    if body.get("raw"):
                        with wave.open(path, "rb") as w:
                            nch = w.getnchannels()
                            a = array.array("h")
                            a.frombytes(w.readframes(w.getnframes()))
                        pcm = mix4(a, nch) if nch > 1 else a
                        txt, dt, conf = asr_decode(pcm)
                        plen = len(pcm)
                    else:
                        txt, ppeak, dt, conf = decode_file(path)
                        plen = 0
                    return self._send({"text": txt, "sec": round(dt, 2),
                                       "conf": round(conf, 2), "samples": plen,
                                       "peak": ppeak if not body.get("raw") else 0,
                                       "fish": _has_fish(txt), "sage": _has_sage(txt),
                                       "mode": STATE["mode"]})
                except Exception as e:
                    return self._send({"err": "%s: %s" % (type(e).__name__, e)})

            if p.startswith("/api/planner/save"):
                # 控制中心增删改：op=add|update|delete, kind=alarm|note|event
                try:
                    import planner as _pl
                    kind, op = body.get("kind", ""), body.get("op", "")
                    item_id, fields = body.get("id"), body.get("fields") or {}
                    if op == "add":
                        return self._send({"ok": True, "id": _pl.item_add(kind, fields)})
                    if op == "update":
                        return self._send({"ok": _pl.item_update(kind, item_id, fields)})
                    if op == "delete":
                        return self._send({"ok": _pl.item_delete(kind, item_id)})
                    return self._send({"err": "bad op"}, 400)
                except Exception as e:
                    return self._send({"err": "%s: %s" % (type(e).__name__, e)})

            if p.startswith("/api/planner/raw"):
                # 控制中心拉原始明细（可编辑）
                try:
                    import planner as _pl
                    return self._send(_pl._load())
                except Exception as e:
                    return self._send({"err": "%s: %s" % (type(e).__name__, e)})

            if p.startswith("/api/planner"):
                # 前端主动拉卡片：kind=alarm|note|event，全部则返回三张
                try:
                    import planner as _pl
                    kind = body.get("kind", "")
                    if kind in ("alarm", "note", "event"):
                        return self._send(_pl.card(kind)["card"])
                    return self._send({"alarms": _pl.card("alarm")["card"],
                                       "notes": _pl.card("note")["card"],
                                       "events": _pl.card("event")["card"]})
                except Exception as e:
                    return self._send({"err": "%s: %s" % (type(e).__name__, e)})

            if p.startswith("/api/debug/answer"):
                # 造一轮假对话推给前端，用来验证界面渲染与语音播报
                q = body.get("text") or "肥鱼肥鱼"
                ev = answer_question(q, notify=True)
                return self._send(ev)

            if p.startswith("/api/turn"):
                if STATE["busy"]:
                    return self._send({"err": "busy", "note": "正在处理上一轮"})
                # 改为 notify=True：逐句 partial 事件推给前端，第一句就能开播。
                # HTTP 响应仍带回完整结果，老版本前端照常工作。
                ev = do_turn(notify=True, max_sec=float(body.get("seconds", 6)))
                return self._send(ev)

            if p.startswith("/api/listen"):
                max_sec = float(body.get("seconds", 6))
                STATE["busy"] = True
                STATE["wake"] = False  # 暂停唤醒循环，避免抢麦克风
                try:
                    with _lock:
                        raw, nch = record(max_sec)
                    if raw is None:
                        return self._send({"err": "record failed"})
                    pcm, peak = finish(raw, nch)
                    if peak < 300:
                        return self._send({"text": "", "peak": peak, "note": "no speech"})
                    txt, dt, conf = asr_decode(pcm)
                    log("listen peak=%d conf=%.2f -> %r (%.2fs)" % (peak, conf, txt, dt))
                    return self._send({"text": txt, "peak": peak, "decode_s": round(dt, 2)})
                finally:
                    STATE["busy"] = False

            if p.startswith("/api/ask"):
                q = body.get("text", "")
                ans = ask_deepseek(q, body.get("history"))
                return self._send({"answer": ans, "mode": STATE["mode"]})

            if p.startswith("/api/speak"):
                # 兼容老前端：给它一段文本，回一个本地合成好的 mp3 地址
                t = (body.get("text") or "").strip()
                try:
                    data = tts_get(t)
                except Exception as e:
                    return self._send({"ok": False, "err": "tts %s" % e}, 502)
                return self._send({"ok": bool(data), "bytes": len(data),
                                   "url": "/api/tts?text=" + quote(t)})

            if p.startswith("/api/system/"):
                # 下拉菜单的关机/重启（root 执行；前端有确认弹窗）
                act = p.rsplit("/", 1)[-1]
                cmd = {"reboot": "reboot", "shutdown": "reboot -p"}.get(act)
                if not cmd:
                    return self._send({"err": "unknown action"}, 400)
                try:
                    subprocess.Popen(["/system/bin/sh", "-c", cmd],
                                   stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL,
                                   env=android_env())
                    log("系统指令：%s" % act)
                    return self._send({"ok": True, "act": act})
                except Exception as e:
                    return self._send({"ok": False, "err": str(e)}, 500)

            self._send({"err": "not found"}, 404)
        except Exception as e:
            log("ERR", traceback.format_exc()[-400:])
            self._send({"err": str(e)}, 500)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    # 先抢端口，抢到再干活。
    # 开机时自启脚本和看门狗会各拉一次，两个进程都去开麦克风会互相踩，
    # 表现就是唤醒时好时坏。谁先 bind 上谁就是正主，另一个安静退出。
    try:
        # 绑 0.0.0.0：PC 浏览器可直接用 http://<设备IP>:8899/control 打开控制中心，
        # 不必再靠 adb forward。仅限本机热点网段使用，勿在公网暴露。
        srv = ThreadingHTTPServer(("0.0.0.0", PORT), H)
    except OSError as e:
        log("端口 %d 已被占用（%s），本进程退出，交给已在跑的那个" % (PORT, e))
        sys.exit(0)

    init_asr()
    _migrate_tts_cache()
    apply_brightness()
    threading.Thread(target=wake_loop, daemon=True).start()
    threading.Thread(target=idle_watch, daemon=True).start()
    threading.Thread(target=wake_watch, daemon=True).start()
    threading.Thread(target=tts_warm, daemon=True).start()
    threading.Thread(target=alarm_watch, daemon=True).start()
    log("listening on 127.0.0.1:%d" % PORT)
    srv.serve_forever()
