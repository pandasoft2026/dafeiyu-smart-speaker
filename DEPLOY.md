# 大肥鱼智能音箱 · 从零部署指南

别人拿到同一台音箱（已 root、装了 Termux + Magisk），从 ADB 连上开始调试，按以下步骤操作。

## 前置条件

| 项目 | 要求 |
|------|------|
| 音箱 | 京鱼座 i8 Pro / SD-DP02，MT8167S，Android 8.1，已 root |
| Termux | 已安装，Python 3 可用 |
| Magisk | 已安装（用于开机自启） |
| 电脑 | 有 adb、能访问 GitHub、能下载模型文件 |
| DeepSeek API key | 一个人名即可 |

## 第一步：ADB 连上音箱

```sh
# 音箱 IP 按实际改（之前用 192.168.137.254，现在可能是 192.168.137.76）
adb connect <音箱IP>:5555
adb devices   # 确认显示 device
```

> 音箱重启后 ADB 端口可能漂移，用 `adb kill-server && adb devices` 重新发现。
> 如果 persist.adb.tcp.port 已设好，重启后自动监听 5555。

## 第二步：推送代码文件

```sh
# 项目根目录
cd <项目目录>

# 核心 Python 服务
adb push asr/service.py        /data/local/tmp/voicebot/
adb push asr/settings.py       /data/local/tmp/voicebot/
adb push asr/config.json       /data/local/tmp/voicebot/
adb push asr/py.sh             /data/local/tmp/voicebot/
adb push asr/planner.py        /data/local/tmp/voicebot/
adb push asr/edge_tts_lite.py  /data/local/tmp/voicebot/
adb push asr/sec_ms_gec.py     /data/local/tmp/voicebot/
adb push asr/ctl.py            /data/local/tmp/voicebot/

# 开机脚本
adb push boot/dafeiyu_boot.sh   /data/local/tmp/voicebot/
adb push boot/voicebot_watchdog.sh /data/local/tmp/voicebot/
adb push boot/voicebot_guard.sh /data/local/tmp/voicebot/
adb push boot/perf.sh           /data/local/tmp/voicebot/
adb push boot/restart_svc.sh    /data/local/tmp/voicebot/

# 给脚本加执行权限
adb shell "chmod +x /data/local/tmp/voicebot/*.sh"
```

## 第三步：安装 APK（含 sherpa-onnx 原生 ASR 服务）

APK 内含 sherpa-onnx 绑定（`SherpaASRService.java`），跑在 `:8898` 端口，
提供流式 ASR、KWS 唤醒词检测、Paraformer 二次解码三个端点。

```sh
# 编译（需要 Android SDK 8.1 + JDK 17，见 build_apk.sh）
cd apk && sh ../build_apk.sh

# 安装到音箱
adb install -r apk/app.apk

# APK 安装后 libonnxruntime.so 等 .so 在 APK 内部，
# py.sh 的 LD_LIBRARY_PATH 指向 APK lib 目录（路径含随机后缀，用 glob 找）
```

> APK 的 lib 路径形如 `/data/app/com.dafeiyu.home-XXXX==/lib/arm/`，
> py.sh 里已写好旧路径，如果 APK 重装后路径变了，需更新 py.sh 第 6 行。

## 第四步：下载并推送模型

模型文件较大（~1GB），从 GitHub releases 或 sherpa-onnx 官方下载。

```sh
# 4.1 sherpa-onnx 流式 Zipformer CTC（主 ASR，~80MB）
#     https://github.com/k2-fsa/sherpa-onnx/releases
#     下载 sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01
adb push <下载目录>/sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01 \
  /data/local/tmp/sherpa/models/

# 4.2 sherpa-onnx KWS 唤醒词模型（~5MB）
adb push <下载目录>/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01 \
  /data/local/tmp/sherpa/models/

# 4.3 sherpa-onnx Paraformer 二次解码（~240MB）
adb push <下载目录>/sherpa-onnx-paraformer-zh-int8-2025-10-07 \
  /data/local/tmp/sherpa/models/

# 4.4 sherpa-onnx 标点模型（~300MB）
adb push <下载目录>/sherpa-onnx-punct-ct-transformer-zh-en-vocab272727-2024-04-12 \
  /data/local/tmp/sherpa/models/

# 4.5 Vosk 兜底模型（~40MB）
#     https://alphacephei.com/vosk/models
#     下载 vosk-model-cn-0.22
adb push <下载目录>/vosk-model-cn-0.22 /data/local/tmp/voicebot/model_big/
```

## 第五步：推送 .so 库

```sh
# Vosk
adb push asr/libvosk_android.so /data/local/tmp/voicebot/

# sherpa-onnx C API（如果 APK 里的不够用）
adb push asr/libsherpa-onnx-c-api.so /data/local/tmp/voicebot/
adb push asr/libonnxruntime.so     /data/local/tmp/voicebot/
```

## 第六步：配置 DeepSeek API key

```sh
adb shell "echo 'sk-你的DeepSeek-key' > /data/local/tmp/voicebot/api_key.conf"
adb shell "chmod 600 /data/local/tmp/voicebot/api_key.conf"
```

## 第七步：部署开机自启 + 看门狗

```sh
# 持久化 ADB 端口（重启后自动监听 5555）
adb shell "su -c '/data/data/com.termux/files/usr/bin/resetprop persist.adb.tcp.port 5555'"
adb shell "su -c '/data/data/com.termux/files/usr/bin/resetprop service.adb.tcp.port 5555'"

# 安装守护脚本到 Magisk service.d（开机 late_start 自动执行）
adb shell "su -c 'mkdir -p /data/adb/service.d'"
adb shell "su -c 'cp /data/local/tmp/voicebot/voicebot_guard.sh /data/adb/service.d/'"
adb shell "su -c 'chmod 755 /data/adb/service.d/voicebot_guard.sh'"

# 安装开机自启脚本
adb shell "su -c 'cp /data/local/tmp/voicebot/dafeiyu_boot.sh /data/adb/service.d/'"
adb shell "su -c 'chmod 755 /data/adb/service.d/dafeiyu_boot.sh'"

# 安装看门狗
adb shell "su -c 'cp /data/local/tmp/voicebot/voicebot_watchdog.sh /data/adb/service.d/'"
adb shell "su -c 'chmod 755 /data/adb/service.d/voicebot_watchdog.sh'"
```

## 第八步：启动服务

```sh
# 重启音箱（触发开机自启脚本）
adb reboot

# 等 60 秒后检查
sleep 60
adb shell "su -c 'tail -20 /data/local/tmp/voicebot/svc.log'"

# 确认端口在听
adb shell "netstat -tln | grep 8899"

# 确认服务健康
adb forward tcp:18899 tcp:8899
curl http://127.0.0.1:18899/health
```

## 第九步：验证

```sh
# 测试 LLM 问答
curl http://127.0.0.1:18899/api/ask -d '{"text":"什么是高血压"}'

# 测试 KWS 唤醒（需要 test_wake_mono.wav）
curl -X POST http://127.0.0.1:18899/api/replay -d '{"path":"/data/local/tmp/voicebot/test_wake_mono.wav"}'

# 切人设
curl http://127.0.0.1:18899/api/mode -d '{"mode":"sage"}'
```

## 常见问题

### py.sh 找不到 python3

Termux 的 python 路径变了。用 `su -c` 启动：
```sh
adb shell "su -c 'cd /data/local/tmp/voicebot && setsid sh py.sh service.py > svc.log 2>&1 &'"
```

### APK 重装后 .so 路径变了

py.sh 第 6 行的 `LD_LIBRARY_PATH` 指向 APK lib 目录，路径含随机后缀。
重装后需更新：
```sh
adb shell "ls /data/app/com.dafeiyu.home-*/lib/arm/"
# 把新路径写进 py.sh 第 6 行
```

### 唤醒词检测不准

1. 检查 KWS keywords.txt 配置（6 个唤醒词）
2. 用 `/api/replay` 回放测试音频，看 KWS 是否命中
3. 调低 `keywordsThreshold`（Java 端默认 0.25，越低越灵敏）

### 回答太短

检查 config.json 的 `max_tokens`（应 ≥500）和 prompt（应要求 40~80 字）。
通过控制中心热更新：`curl -X POST http://127.0.0.1:18899/api/config/apply`

### 模型加载慢

Paraformer 238MB 首次加载 ~50s，之后会缓存。流式 CTC 实时出结果，
Paraformer 后台异步跑，不阻塞对话。

## 目录结构（设备端）

```
/data/local/tmp/voicebot/
  service.py           主服务（HTTP :8899）
  settings.py          集中配置
  config.json          运行时配置
  py.sh                Termux Python 启动器
  planner.py           闹钟/备忘/日程
  edge_tts_lite.py     TTS WebSocket 客户端
  sec_ms_gec.py        微软签名
  api_key.conf         DeepSeek key（勿提交）
  *.sh                 开机/看门狗/守护脚本
  model_big/           Vosk 兜底模型
  libvosk_android.so   Vosk 库
  tts_cache/           TTS 缓存（tmpfs）

/data/local/tmp/sherpa/models/
  sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01/   流式 ASR
  sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01/         KWS 唤醒
  sherpa-onnx-paraformer-zh-int8-2025-10-07/                      Paraformer
  sherpa-onnx-punct-ct-transformer-zh-en-vocab272727-2024-04-12/  标点

/data/adb/service.d/    Magisk 开机自启
  dafeiyu_boot.sh       开机：音量/息屏/ADB/启动服务
  voicebot_watchdog.sh  看门狗：每 30s 检查端口
  voicebot_guard.sh     ADB 端口持久化
```
