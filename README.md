# 大肥鱼 · 把智能音箱改造成本地 ASR + AI 对话助手

把一台闲置的安卓智能音箱（京鱼座 i8 Pro / SD-DP02，MT8167S，Android 8.1，1GB RAM）
改造成带唤醒词、本地离线语音识别、DeepSeek 问答和本地 TTS 的语音助手。

整个项目跑在音箱上。**不需要一直开着电脑。**

## 它能做什么

- 唤醒词「肥鱼肥鱼」，灭屏状态下也能唤醒并点亮屏幕
- 触摸按钮唤醒；10 分钟无操作自动息屏，唤醒服务继续运行
- 本地离线 ASR（sherpa-onnx Zipformer CTC，Vosk 兜底），识别不上云
- 全程设备端 TTS，用微软 Edge 朗读服务的流式协议，电脑不参与
- 两套人设：大肥鱼（甜美女声）／梁圣（年轻霸总男声），语音指令可切换
- 自绘音量条，音量固定 20%；看门狗崩溃自愈、断电重启自恢复
- 日历三件套：闹钟（到点播报）、备忘录、日程，语音/控制中心双通道管理

## 更新日志

**v0.60（2026-12-01）**：唤醒识别从 Vosk 流式升级为 sherpa-onnx Zipformer CTC
整段解码（修漏唤醒）；CTC 末尾静音冲刷修识别不全；麦克风按钮卡红修复；
API 建的闹钟时间归一化（此前永远不会响）。

**v0.59（2026-12-01）**：修复按钮路径重复上屏；新增指令词同音纠错表。

完整版本历史见 [CHANGELOG.md](CHANGELOG.md)（0.1 起每次推送递增一个小版本）。

## 架构

```
麦克风 → tinycap (4 通道) → 能量门控 → sherpa-onnx CTC 整段识别 → 意图分流
                                              ├─ 人设切换 → 本地 TTS 播报
                                              └─ DeepSeek API → 设备端 TTS → 播放
```

唤醒走能量门控：安静时只查四路峰值（几乎零开销），有人声开闸累积音频，
静音 1.6s 或 4s 超时关闸，整段送 sherpa 解码，命中唤醒词立即响应。
sherpa 不可用时自动降级 Vosk。

设备端常驻进程：

| 进程 | 作用 |
|---|---|
| `service.py` | 主服务，HTTP `127.0.0.1:8899`，含 ASR / 唤醒 / TTS / API |
| `voicebot_watchdog.sh` | 每 30 秒检查进程和端口，异常自动拉起 |
| `dafeiyu_boot.sh` | 开机自启：音量、息屏策略、ADB 端口、启动服务 |

前端是 WebView 加载的单页 `apk/assets/index.html`，通过 HTTP 和本地服务通信。

## 目录

```
asr/
  service.py           主服务（ASR / 唤醒 / TTS / API）
  planner.py           闹钟/备忘录/日程存储与解析
  edge_tts_lite.py     纯标准库实现的 Edge TTS WebSocket 客户端
  sec_ms_gec.py        微软 Sec-MS-GEC 请求签名
  ctl.py               命令行调试工具
  py.sh                Termux Python 启动器
  test_wake_logic.py   唤醒判定离线单测（22 例）
  test_planner.py      日历三件套 CRUD + 触发链路自测
  *.py                 各类诊断/自测脚本
apk/
  src/.../MainActivity.java   桌面应用入口
  src/.../SherpaASRService.java  sherpa-onnx 原生 ASR 服务（:8898）
  assets/index.html           界面与交互逻辑
boot/
  dafeiyu_boot.sh      开机自启
  voicebot_watchdog.sh 看门狗
  voicebot_guard.sh    ADB 端口持久化
  perf.sh              性能模式
tools/                 部署与诊断脚本
docs/自测报告.md        完整的实测记录
```

## 部署

### 前置条件

- 一台已 root、装了 Termux 的安卓 8.1 音箱（armv7 / arm64 均可）
- `adb connect <音箱IP>:5555` 能连上
- 一个 DeepSeek API key

### 依赖（本仓库不含，需自行下载）

| 依赖 | 说明 |
|---|---|
| sherpa-onnx 中文流式模型 | `sherpa-onnx-streaming-zipformer-small-ctc-zh-int8`（主识别器，含 silero VAD） |
| `libvosk_android.so` + Vosk 小模型 | Vosk 兜底识别器（sherpa 不可用时降级） |
| Termux Python 3 | 设备端解释器 |
| Android SDK 8.1 | 仅重新编译桌面 APK 时需要 |

第三方二进制不随本仓库分发，避免许可证冲突和仓库体积爆炸。

### 配置

1. 在所有脚本里把 `SPEAKER_IP` 环境变量设成你的音箱 IP。
   `ah.sh` / `cdp.sh` 等默认值为示例地址 `192.168.1.50`，直接用会连不上。
2. 在设备上创建 `/data/local/tmp/voicebot/api_key.conf`，内容只有一行 DeepSeek key。
   **这个文件绝不要提交到 git**（已在 `.gitignore` 中）。
3. 按 `tools/` 下各脚本的注释把服务和开机脚本推到设备对应目录。

### 常用调试

```sh
./ah.sh shell "su -c 'tail -f /data/local/tmp/voicebot/svc.log'"   # 看服务日志
sh py.sh ctl.py health                                            # 健康检查
sh py.sh ctl.py mode fish                                         # 切人设
```

## TTS 的实现说明

微软 Edge 朗读服务是 WebSocket 协议，官方 `edge-tts` 依赖 aiohttp，
在这台 armv7 的 Python 3.14 上装不了。所以 `edge_tts_lite.py` 用标准库
手写了 TLS + WebSocket 客户端，直接从服务收 mp3。

关键实现点：

- `Sec-MS-GEC` 签名算法见 `asr/sec_ms_gec.py`。微软在标准 SHA-256 上改了
  初始状态、轮常量和消息扩展，还混了自定义摘要，不能直接用标准库算。
- 建连时对多个 IP 并发竞速：某些网络下 Bing 的两个 A 记录有一个不通，
  顺序尝试会吃满超时（实测 20 秒）。
- 合成结果缓存在 `/dev`（tmpfs），同一句话第二次约 10ms。
- DeepSeek 流式输出，第一句生成完就推给前端开播（实测首句 660ms）
- 前端按句切分、用单一队列顺序播放，新句子只入队不打断当前播放
- TTS WebSocket 连接复用池：同一条连接连续合成多句，后续句省掉握手
- 固定话术开机预合成，问候语命中缓存零等待
- 静音判停 0.45s（回放验证过：0.35s 会误切 500ms 句中停顿）
- 唤醒瞬间无声预热 TTS 连接池，回答时省掉握手

## 许可

MIT，见 [LICENSE](LICENSE)。

注意：本项目不包含任何第三方二进制、固件镜像或模型文件，
这些资源的许可证由各自所有者规定。
