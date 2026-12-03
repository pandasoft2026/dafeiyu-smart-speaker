# 更新日志

## v0.87 — 2026-12-03

### 语音识别三步升级
- **流式 ASR**：Zipformer CTC 实时增量识别，录音时 partial 结果实时推前端显示
- **Paraformer 二次解码**：流式 final 后用完整 PCM 重新识别，提升准确率（按需加载，用完即释放，避免 OOM）
- **KWS 唤醒词**：Zipformer transducer 模型（3.3M 参数），6 个自定义唤醒词（肥鱼肥鱼/你好肥鱼/召唤梁圣/召唤大肥鱼/切换梁圣/切换大肥鱼）
- **标点恢复**：Python 规则-based（设备 1GB 内存无法加载 294MB ONNX 标点模型）

### UI 调整
- 快捷设置面板：删除"熄屏""亮屏"按钮和"自动"标签，30秒/2分钟/5分钟/永不 上移到"息屏"同一行
- 大肥鱼微浮动画：`translate3d(0,-4px,0)` 5s 慢周期，纯合成器操作开销 <0.05 核（旧版 rotate+11px+1.5s 吃 0.6 核）
- 动画豁免于 `cc-noanim` 全局禁用，始终运行

### 关键修复
- 流式 ASR HTTP headers 未消费导致 PCM 数据污染
- 请求体 chunked encoding 与 Java 端 raw read 不兼容
- adb forward 不传播 shutdown(SHUT_WR)，改用读超时兜底
- 识别器冷启动 12s → 预创建零延迟
