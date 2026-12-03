# 大肥鱼智能音箱 — 代码交付包 v0.84

> 交付对象：代码专家评审
> 日期：2026-12-02
> 当前版本：v0.84（versionCode=84）

---

## 一、项目概述

大肥鱼是一台基于 Android 8.1 的智能音箱，运行在无 SystemUI 的精简固件上。
应用采用 **WebView + HTML 前端** + **Java 后端桥接** + **Python 语音服务** 三层架构，
支持两套人设（fish 大肥鱼 / sage 梁圣），实现语音唤醒、离线 ASR、LLM 对话、TTS 播报。

### 核心功能

| 功能 | 实现方式 |
|------|----------|
| 语音唤醒 | sherpa-onnx 流式 ASR + VAD 切段，常驻监听关键词 |
| 语音识别 | sherpa-onnx Zipformer CTC（设备端原生，端口 8898） |
| 对话生成 | DeepSeek API（Python 后端转发） |
| 语音合成 | Edge TTS（Python 后端合成 MP3，Java MediaPlayer 播放） |
| 行情/天气 | Python 后端抓取，WebView 轮询渲染 |
| 系统监控 | Java 直读 /proc，@JavascriptInterface 桥接 |
| 亮度/音量 | Java AudioManager/Settings 直调，绕过 HTTP 链路 |
| 下拉菜单 | 原生 fixed 定位面板，滑块直调 Java API |
| 息屏管理 | Python 服务端 root 注入 POWER 键，10 分钟空闲触发 |

---

## 二、硬件配置

### 设备规格

| 项目 | 参数 |
|------|------|
| SoC | MediaTek 4×A35（ARMv7，armeabi-v7a） |
| Android | 8.1（API 27，minSdk=26） |
| RAM | 2GB |
| 存储 | eMMC（约 16GB，已用 11GB 写放大问题已规避） |
| 屏幕 | 800×1280 竖屏（应用设计为 1280×800 横屏，scale 自适应） |
| 音频 | MTK tinycap（录音）/ tinyplay（仅 WAV）/ Android MediaPlayer（MP3） |
| SystemUI | **无**（精简固件，音量键/息屏需自行处理） |
| Root | 有（Python 服务端可注入 POWER 键熄屏） |
| ADB | 192.168.137.x:5555（IP 漂移，需扫描） |

### 关键硬件约束

1. **无 SystemUI**：音量键在 PhoneWindowManager 层被消费，Activity 的 dispatchKeyEvent 收不到。
   改用 ContentObserver 监听 Settings.System.CONTENT_URI 变化。
2. **tinyplay 不支持 MP3**：TTS 合成的 MP3 必须用 Android MediaPlayer 播放。
3. **eMMC 写放大**：录音落盘必须走 /dev（tmpfs），不能写 /data。
4. **息屏不生效**：系统 screen_off_timeout 走到"做梦"无人接手，由 Python 服务端用 root 注入 POWER 键实现。
5. **WebView 版本**：Chromium 61（Chrome 61），不支持 CSS `inset` / `flex gap`，必须用显式 top/left/right/bottom + margin。

---

## 三、代码结构

```
交付包_大肥鱼v0.84/
├── README.md                          ← 本文件
├── apk/
│   ├── AndroidManifest.xml            ← 应用清单（versionCode=84）
│   ├── assets/
│   │   └── index.html                 ← 前端 UI（HTML+CSS+JS，~1810 行）
│   └── src/com/dafeiyu/home/
│       ├── MainActivity.java          ← WebView Activity + @JavascriptInterface 桥接（~463 行）
│       └── SherpaASRService.java      ← sherpa-onnx ASR 原生服务（端口 8898，~377 行）
├── asr/
│   └── service.py                     ← Python 语音服务（HTTP :8899，~2698 行）
├── boot/
│   └── restart_svc.sh                 ← 设备端服务重启脚本（需 root）
└── build_apk.sh                      ← APK 构建脚本（aapt+javac+dx+apksigner）
```

### 架构图

```
┌─────────────────────────────────────────────────────────┐
│                    Android 设备 (API 27)                 │
│                                                         │
│  ┌─────────────────────────────────────────────────┐   │
│  │  MainActivity.java (WebView)                     │   │
│  │  ┌───────────────────────────────────────────┐  │   │
│  │  │ index.html (前端 UI)                       │  │   │
│  │  │  - 两套人设：fish(浅色) / sage(深色)        │  │   │
│  │  │  - 行情/天气/时钟/对话/设置面板             │  │   │
│  │  │  - @JavascriptInterface → Java 直调系统 API │  │   │
│  │  └───────────────┬───────────────────────────┘  │   │
│  │                  │ HTTP (127.0.0.1:8899)         │   │
│  └──────────────────┼──────────────────────────────┘   │
│                     │                                   │
│  ┌──────────────────┴──────────────────────────────┐   │
│  │  service.py (Python 语音服务)                    │   │
│  │  - ASR: 调用 8898 sherpa-onnx / Vosk 兜底        │   │
│  │  - LLM: DeepSeek API                            │   │
│  │  - TTS: Edge TTS 合成 MP3                       │   │
│  │  - 息屏: root 注入 POWER 键                     │   │
│  │  - 行情/天气: 后台抓取缓存                       │   │
│  └──────────────────┬──────────────────────────────┘   │
│                     │ HTTP (127.0.0.1:8898)             │
│  ┌──────────────────┴──────────────────────────────┐   │
│  │  SherpaASRService.java (原生 ASR)                │   │
│  │  - sherpa-onnx + Zipformer CTC 模型             │   │
│  │  - VAD 切段 (Silero VAD)                         │   │
│  │  - 热词: 闹钟/备忘/肥鱼/梁圣...                  │   │
│  └─────────────────────────────────────────────────┘   │
│                                                         │
│  音频: tinycap(录音) → MediaPlayer(播放 MP3)            │
└─────────────────────────────────────────────────────────┘
```

---

## 四、关键设计决策

### 4.1 @JavascriptInterface 桥接（性能优化）

**问题**：HTML 滑块操作走 HTTP→Python→subprocess 链路，延迟 230ms。

**方案**：Java Activity 暴露 `@JavascriptInterface` 方法，HTML 直接调用，
绕过整条 HTTP 链路，响应 <5ms。

| 桥接方法 | 用途 | 替代的 HTTP 链路 |
|----------|------|------------------|
| `setVolumeDirect(int)` | 音量直调 | `/api/config/save` → subprocess media volume |
| `setBrightnessDirect(float)` | 亮度直调 | `/api/config/save` → subprocess settings |
| `rebootDevice()` | 重启 | `/api/system/reboot` → subprocess reboot |
| `shutdownDevice()` | 关机 | `/api/system/shutdown` → subprocess |
| `getVolume()` | 读音量 | `/api/volume` → subprocess media volume --get |
| `getMonitor()` | 系统监控 | `/api/monitor` → Python 读 /proc |
| `playTTS(String)` | 播 TTS | HTTP 下载 → tinyplay（不支持 MP3） |

### 4.2 下拉菜单 position:fixed 修复

**问题**：`#stage` 有 `transform:scale()`，里面的 `position:fixed` 元素相对 stage 定位而非 viewport，导致下拉菜单错位。

**方案**：将 `qshandle`/`qs`/`qsback` 移到 `#stage` 外面，作为 `<body>` 直接子级。

### 4.3 息屏管理

**问题**：固件无 SystemUI，系统 screen_off_timeout 走到"做梦"无人接手。

**方案**：Python 服务端用 root 权限注入 POWER 键熄屏。
Java 端 `poke()` 通过 HTTP `/api/activity` 通知服务端"有人在操作"，重置 10 分钟倒计时。

### 4.4 录音落盘路径

**问题**：tinycap 128KB/s 连续写入 /data，11GB/天 flash 写放大，一年磨穿 eMMC。

**方案**：录音文件统一落 `/dev`（tmpfs），写内存零磨损。

### 4.5 sherpa-onnx indy 字节码

**问题**：sherpa-onnx Java 绑定由 JDK17 编译，产生 invokedynamic 字节码，
dx 默认按 min-sdk=1 拒绝。

**方案**：dx 命令加 `--min-sdk-version=26`（设备 Android 8.1 原生支持 indy）。

---

## 五、构建说明

### 前置条件

- JDK 17（`sdk_dl/jdk-17.0.2`）
- Android SDK build tools 8.1（`sdk_dl/bt/android-8.1.0`）
- Android platform 8.1（`sdk_dl/plat/android-8.1.0/android.jar`）
- 签名口令环境变量 `KS_PASS`

### 构建命令

```bash
export KS_PASS='your_password'
bash build_apk.sh
```

### 构建产物

`apk/app.apk`（约 21MB，含 sherpa-onnx .so + 模型 + 前端资源）

### 安装

```bash
adb push apk/app.apk /data/local/tmp/dfy.apk
adb shell pm install -r /data/local/tmp/dfy.apk
adb shell am start -n com.dafeiyu.home/.MainActivity
```

---

## 六、两套人设

| 维度 | fish（大肥鱼） | sage（梁圣） |
|------|---------------|-------------|
| 主题色 | 浅色蓝 `#E9F5FF` | 深色 `#060C15` |
| 语音 | zh-CN-XiaoyiNeural（软萌） | zh-CN-YunjianNeural（沉稳） |
| 音调 | pitch +28, rate +4 | pitch -22, rate -18 |
| 对话风格 | 撒娇短句，20 字内 | 古风简短，俯瞰苍生 |
| 头像 | avatar_192.png | avatar_sage.png |
| 背景图 | char_620.png | sage_bg.jpg |
| 下拉菜单 | 蓝灰半透明 | 金棕半透明 |
| 麦克风激活 | 蓝色脉冲 | 金色渐变反色 |

切换方式：前端 `api('/api/mode', {mode:'fish'|'sage'})`，服务端热切换人设配置。

---

## 七、已知限制

1. **WebView Chromium 61**：不支持 CSS `inset`、`flex gap`，必须用兼容写法。
2. **tinyplay 不支持 MP3**：TTS 必须用 Android MediaPlayer。
3. **无 SystemUI**：音量键、息屏需自行处理。
4. **设备 IP 漂移**：ADB 地址不固定，需扫描网段。
5. **eMMC 寿命**：录音必须走 tmpfs，不能写 /data。
6. **sherpa-onnx 模型体积**：约 40MB（含 ONNX + tokens + VAD），首次加载慢。
