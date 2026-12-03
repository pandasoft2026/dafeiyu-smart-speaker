# 大肥鱼 · 把智能音箱改造成本地 ASR + AI 对话助手

把一台闲置的安卓智能音箱（京鱼座 i8 Pro / SD-DP02，MT8167S，Android 8.1，1GB RAM）
改造成带唤醒词、本地离线语音识别、DeepSeek 问答和本地 TTS 的语音助手。

整个项目跑在音箱上。**不需要一直开着电脑。**

## 它能做什么

- 唤醒词「肥鱼肥鱼」，灭屏状态下也能唤醒并点亮屏幕
- 触摸按钮唤醒；10 分钟无操作自动息屏，唤醒服务继续运行
- 本地离线 ASR（sherpa-onnx Zipformer CTC + Paraformer 二次解码，Vosk 兜底），识别不上云
- 全程设备端 TTS，用微软 Edge 朗读服务的流式协议，电脑不参与
- 两套人设：大肥鱼（甜美女声）／梁圣（年轻霸总男声），语音指令可切换
- 自绘音量条，音量固定 20%；看门狗崩溃自愈、断电重启自恢复
- 日历三件套：闹钟（到点播报）、备忘录、日程，语音/控制中心双通道管理
- KWS 唤醒词检测（Zipformer 3.3M 专用模型），比通用 ASR 准得多
- 流式 ASR：边录边解码，partial 实时推前端，体感延迟从秒级降到百毫秒级
- 回答质量提升：40~80 字先给结论再解释，不再敷衍短语

## 更新日志

版本号从 0.1 起按每次推送递增。每天最多一个版本号，历史记录取当日最后一个版本号，所有更改合并到该条。

| 版本 | 日期 | Commit | 更新内容 |
|------|------|--------|----------|
| 0.3 | 2026-11-21 | 8aadfd4 | 初始版本：本地离线 ASR + 设备端 TTS；流式回复、TTS 连接复用与预热话术；README 补充流式延迟实测数据 |
| 0.4 | 2026-11-22 | 963f37f | 新增第二轮自测与优化方案评估 |
| 0.10 | 2026-11-23 | 839379b | 方案 D+A：唤醒预热与安全 ASR 端点；首句后动态判停；断点续传下载脚本；开源项目评估报告；方向 1/3 调研结论与 sherpa 下载工具 |
| 0.21 | 2026-11-24 | 5945762 | 文档：补充 i8 Pro 改造项目介绍；右下角 token/余额/模型状态窗；三行状态条与 GitHub star；顶栏行情/天气看板；严格唤醒词、常驻暗亮度、紧凑状态条；BUILD 号与设备同步 |
| 0.28 | 2026-11-25 | 4a3188b | 成都五日天气预报、天气感知回答、唤醒词归一、分流一致性；外放测试结论；实时拾音峰值诊断；修复唤醒末句截断（静音判停 1.2s→1.6s）；延迟优化（TTS 池补充与重试、语音播报精简提示词）；TTS 缓存迁至 /data 持久化；回环测试脚本脱敏内网 IP |
| 0.38 | 2026-11-27 | 31863cb | UI：四大指数分色、梁圣主题可读性、消除间距；修复对话录音截断（4 路麦通道落盘 turn_last.wav）；修复误唤醒（4 秒开闸超时+严格句首匹配+长度/峰值守卫）；识别批量修复（短结果重试、复检门限、重复气泡、同音字）；移除废弃 PC TTS 兜底；梁圣音色换云健、问候语迭代、梁圣人设改隐世老祖风格；系统提示词注入当前日期时间；新增语音闹钟/备忘/日程 |
| 0.39 | 2026-11-28 | 4d656e4 | 修复卡片重复：只在 turn 事件带 card，不再单独推 card 事件 |
| 0.41 | 2026-11-29 | 4b3e3cd | 新增网页控制中心：LLM/ASR/TTS/UI/提示词配置与事项增删改，热更新；修复配置初始化顺序 bug |
| 0.56 | 2026-11-30 | b1d14e3 | 充电限制探测脚本与 80% 上限 root 守护；通过 jd-battery charger_en 实现 80% 限充并加入 Magisk 开机自启；脱敏内网 IP；修复状态窗启动竞态；新增左右对称系统监控；底部窗格对齐；两侧窗格等宽、电量条显绿、行情天气紧凑；UI 优化（用量标签、时钟字号、状态文案、删天气 chip、加日期）；对话区滚动与上下边缘提示；HTTP 服务改绑 0.0.0.0；整理更新日志体系；新增安卓设备可迁移性评估文档；梁圣底部提示与回弹动效 |
| 0.80 | 2026-12-01 | 3c4a4bf | 修复回看误唤醒；天气行加 IP 定位城市与气象分色；行情加恒生指数；事件去重防重复记录/回复；修复按钮路径重复上屏；新增指令词同音纠错表；唤醒解码切 sherpa-onnx CTC 整段识别；CTC 尾字冲刷；麦克风按钮卡红修复；API 建闹钟时间归一化；行情条显示数据抓取时间；更新日志并入 README 首页；README 架构章节新增设备端自闭环链路表；限充守护加心跳日志并注册开机自启；行情抓取间隔默认 5 秒且控制中心可改；天气间隔可配；开场问候语可配；控制中心展示当前唤醒词；新增 tools/adbx.sh；修 planner 三个解析 bug；行情抓取时间显示加秒；唤醒解码从 Vosk 切 sherpa 整段；流式 ASR 改造（record_and_stream_asr 边录边解码，partial 实时推前端）；Paraformer 二次解码 + 标点恢复；KWS 唤醒词检测（Java /kws 端点，Zipformer 3.3M）；下拉菜单（手动熄屏/亮屏 + 自动息屏开关）；亮度/音量滑块直调系统 API；滑块行距加大与动效；监控延迟改走真实 LLM API；UI 语音标注引擎名、安卓式电池、监控文字行；顶部下拉快捷设置；全面提速（桥接到 Java）；滑块直调 Java 系统 API |
| 0.83 | 2026-12-02 | aedd4b6 | 滑块延迟优化（亮度 150ms 节流、音量防抖 120ms）；看门狗判据改为纯 netstat；梁圣界面 7 项修复（白线/行情时间色/天气字号/删系统消息/下拉菜单/麦克风按下图/滚动弹跳） |
| 0.84 | 2026-12-03 | 60a71cf | 流式 ASR + Paraformer 异步 + KWS 唤醒 + 4 声道修复 + 回答质量提升；新增系统设置悬浮返回按钮 |

## 架构

```
麦克风 → tinycap (4 通道) → 能量门控 → sherpa-onnx CTC 整段识别 → 意图分流
                                              ├─ KWS 唤醒词检测（优先）
                                              ├─ Paraformer 二次解码（异步）
                                              └─ DeepSeek API → 设备端 TTS → 播放
```

唤醒走能量门控：安静时只查四路峰值（几乎零开销），有人声开闸累积音频，
静音 1.6s 或 4s 超时关闸，整段送 KWS 唤醒词检测（命中即返回），
未命中回退 sherpa 通用 ASR 解码。sherpa 不可用时自动降级 Vosk。

对话走流式 ASR：record_and_stream_asr 边录边送 PCM 到 Java sherpa 流式端点，
partial 实时推前端，说完即出 final。Paraformer 在后台线程异步跑二次解码，
最多等 3s，超时用 CTC 结果先走，不阻塞主线程。

设备端常驻进程：

| 进程 | 作用 |
|---|---|
| `service.py` | 主服务，HTTP `127.0.0.1:8899`，含 ASR / 唤醒 / TTS / API |
| `voicebot_watchdog.sh` | 每 30 秒检查进程和端口，异常自动拉起 |
| `dafeiyu_boot.sh` | 开机自启：音量、息屏策略、ADB 端口、启动服务 |

前端是 WebView 加载的单页 `apk/assets/index.html`，通过 HTTP 和本地服务通信。

### 设备端自闭环：不需要 PC

有网的情况下，音箱完全独立运行，整条链路跑在设备上：

| 环节 | 跑在哪 | 依赖 |
|---|---|---|
| 拾音 tinycap | 设备 | 无 |
| 唤醒 + 能量门控 | 设备 `service.py` | 无 |
| KWS 唤醒词检测 | 设备原生 App `:8898` | 无（模型本地） |
| ASR（sherpa CTC 流式） | 设备原生 App `:8898` | 无（模型本地） |
| ASR 二次解码（Paraformer） | 设备原生 App `:8898` | 无（模型本地） |
| ASR 兜底（Vosk） | 设备 | 无（模型本地） |
| 意图分流 | 设备 `service.py` | 无 |
| LLM 问答 | 设备直连 `api.deepseek.com` | 只需网 |
| TTS 合成 | 设备 `edge_tts_lite.py` 直连微软 Edge | 只需网 |
| 行情 / 天气 | 设备直连各数据 API | 只需网 |
| 界面 WebView | 设备 APK 内 | 无（API 指向本机 `127.0.0.1:8899`） |
| 看门狗 / 开机自启 | 设备 `boot/` 脚本 | 无 |

**音箱 + 网络 = 全部功能可用。** 断网时只剩走云的三样失效：LLM 问答、
TTS 播报、行情/天气。唤醒、本地 ASR 识别、意图分流、人设切换、闹钟/备忘录/
日程、息屏策略、看门狗自愈全部离线工作。

PC 相关的代码引用只剩历史注释（TTS 原本跑在 PC 8900 端口）和可选便利：
PC 浏览器打开控制中心（`http://<设备IP>:8899/control`）调试用、PC 喇叭回环
测试做诊断。**首次部署和改代码**才需要 PC（adb 推文件、编译 APK），运行期
零依赖。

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
| sherpa-onnx KWS 模型 | `sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01`（唤醒词检测） |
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
