package com.dafeiyu.home;

import android.content.Context;
import android.util.Log;

import com.k2fsa.sherpa.onnx.OnlineModelConfig;
import com.k2fsa.sherpa.onnx.OnlineRecognizer;
import com.k2fsa.sherpa.onnx.OnlineRecognizerConfig;
import com.k2fsa.sherpa.onnx.OnlineStream;
import com.k2fsa.sherpa.onnx.OnlineZipformer2CtcModelConfig;
import com.k2fsa.sherpa.onnx.OnlineRecognizerResult;
import com.k2fsa.sherpa.onnx.Vad;
import com.k2fsa.sherpa.onnx.VadModelConfig;
import com.k2fsa.sherpa.onnx.SileroVadModelConfig;
<<<<<<< HEAD
=======
import com.k2fsa.sherpa.onnx.OfflineRecognizer;
import com.k2fsa.sherpa.onnx.OfflineRecognizerConfig;
import com.k2fsa.sherpa.onnx.OfflineModelConfig;
import com.k2fsa.sherpa.onnx.OfflineParaformerModelConfig;
import com.k2fsa.sherpa.onnx.OfflineStream;
import com.k2fsa.sherpa.onnx.OfflineRecognizerResult;
import com.k2fsa.sherpa.onnx.OfflinePunctuation;
import com.k2fsa.sherpa.onnx.OfflinePunctuationConfig;
import com.k2fsa.sherpa.onnx.OfflinePunctuationModelConfig;
import com.k2fsa.sherpa.onnx.KeywordSpotter;
import com.k2fsa.sherpa.onnx.KeywordSpotterConfig;
import com.k2fsa.sherpa.onnx.KeywordSpotterResult;
>>>>>>> 83ddf2c (feat: 流式ASR + Paraformer二次解码 + KWS唤醒词 + 低开销微浮动画)

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * 原生 sherpa-onnx ASR 服务
 * 在 Android 进程内加载 sherpa-onnx + 中文 Zipformer CTC 模型，
 * 通过 HTTP 接收 PCM 音频并返回识别文本，供 Python 后端调用。
 *
 * 端口: 8898
 * 接口:
 *   POST /asr   body=raw PCM(16kHz 16-bit mono) -> {"text":"..."}
 *   POST /vad   body=raw PCM(16kHz 16-bit mono) -> {"segments":[...]}
 *   GET  /health -> {"status":"ok"}
 */
public class SherpaASRService {
    private static final String TAG = "SHERPA_SVC";
    private static final int PORT = 8898;
    private static final int SAMPLE_RATE = 16000;

    private final Context ctx;
    private ServerSocket server;
    private ExecutorService pool;
    private volatile boolean running = false;
<<<<<<< HEAD
=======
    private volatile boolean started = false;  // v0.85：生命周期状态，防 start/stop 竞态
>>>>>>> 83ddf2c (feat: 流式ASR + Paraformer二次解码 + KWS唤醒词 + 低开销微浮动画)

    // 识别器和 VAD，按需创建
    private OnlineRecognizer recognizer;
    private Vad vad;
    private String modelDir;
    private final Object asrLock = new Object();

<<<<<<< HEAD
    // 热词文件
    private static final String[] HOTWORDS = {
        "闹钟", "备忘", "提醒", "日程", "肥鱼", "梁圣",
        "大肥鱼", "设置", "查看", "播放", "暂停", "停止",
        "今天", "明天", "昨天", "时间", "几点", "分钟",
        "天气", "新闻", "音乐", "故事", "笑话", "百科",
=======
    // Paraformer 离线识别器（按需加载，用完即释放，避免 OOM）
    private final Object offlineLock = new Object();
    // 标点模型
    private OfflinePunctuation punctuation;
    // KWS 唤醒词检测
    private KeywordSpotter kws;
    private final Object kwsLock = new Object();

    // 热词文件（高权重词，CTC 模型对短词/专有名词识别弱，热词加权纠正）
    private static final String[] HOTWORDS = {
        // 人设名（最高频，必须加权）
        "大肥鱼", "肥鱼", "肥肥鱼", "梁圣",
        // 语音指令
        "闹钟", "备忘", "提醒", "日程", "设置", "查看",
        "播放", "暂停", "停止", "关闭", "打开",
        // 时间
        "今天", "明天", "昨天", "现在", "时间", "几点", "分钟", "小时",
        // 常用
        "天气", "新闻", "音乐", "故事", "笑话", "百科", "搜索",
        "天气预报", "今天天气",
>>>>>>> 83ddf2c (feat: 流式ASR + Paraformer二次解码 + KWS唤醒词 + 低开销微浮动画)
    };

    public SherpaASRService(Context context) {
        this.ctx = context;
    }

    /** 启动服务（异步） */
    public void start() {
        new Thread(new Runnable() {
            public void run() {
                try {
<<<<<<< HEAD
                    modelDir = prepareModel();
                    Log.i(TAG, "模型就绪: " + modelDir);
                    server = new ServerSocket(PORT);
                    running = true;
=======
                    // v0.85：原生库只加载一次（在启动时，而非每次 ASR 请求）
                    try {
                        System.loadLibrary("onnxruntime");
                        System.loadLibrary("sherpa-onnx-c-api");
                        System.loadLibrary("sherpa-onnx-cxx-api");
                        System.loadLibrary("sherpa-onnx-jni");
                        Log.i(TAG, "sherpa .so 加载成功");
                    } catch (Exception e) {
                        Log.e(TAG, "loadLibrary 失败: " + e);
                    }
                    modelDir = prepareModel();
                    Log.i(TAG, "模型就绪: " + modelDir);
                    // 预创建识别器，避免首次请求时 12 秒冷启动延迟
                    try {
                        recognizer = createRecognizer();
                        Log.i(TAG, "识别器预创建完成");
                    } catch (Exception e) {
                        Log.e(TAG, "预创建识别器失败: " + e);
                    }
                    // Paraformer 按需加载：模型存在才创建，但不在启动时预加载
                    // （238MB 模型 + 26MB 流式模型同时加载会 OOM）
                    try {
                        if (new File(PARAFORMER_DIR + "/model.int8.onnx").exists()) {
                            Log.i(TAG, "Paraformer 模型就绪，按需加载");
                        } else {
                            Log.i(TAG, "Paraformer 模型不存在");
                        }
                    } catch (Exception e) {
                        Log.e(TAG, "检查 Paraformer 失败: " + e);
                    }
                    // 预创建标点模型
                    try {
                        if (new File(PUNCT_DIR + "/model.onnx").exists()) {
                            punctuation = createPunctuation();
                            Log.i(TAG, "标点模型预创建完成");
                        } else {
                            Log.i(TAG, "标点模型不存在，跳过预创建");
                        }
                    } catch (Exception e) {
                        Log.e(TAG, "预创建标点模型失败: " + e);
                    }
                    // 预创建 KWS 唤醒词检测器
                    try {
                        if (new File(KWS_DIR + "/encoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx").exists()) {
                            kws = createKws();
                            Log.i(TAG, "KWS 预创建完成");
                        } else {
                            Log.i(TAG, "KWS 模型不存在，跳过预创建");
                        }
                    } catch (Exception e) {
                        Log.e(TAG, "预创建 KWS 失败: " + e);
                    }
                    server = new ServerSocket(PORT);
                    running = true;
                    started = true;
>>>>>>> 83ddf2c (feat: 流式ASR + Paraformer二次解码 + KWS唤醒词 + 低开销微浮动画)
                    pool = Executors.newFixedThreadPool(2);
                    Log.i(TAG, "HTTP 服务监听 " + PORT);
                    while (running) {
                        try {
                            Socket client = server.accept();
                            pool.submit(new Runnable() {
                                public void run() { handleClient(client); }
                            });
                        } catch (Exception e) {
                            if (running) Log.e(TAG, "accept 失败: " + e);
                        }
                    }
                } catch (Exception e) {
                    Log.e(TAG, "启动失败: " + e);
                }
            }
        }, "sherpa-svc").start();
    }

    public void stop() {
        running = false;
<<<<<<< HEAD
=======
        started = false;  // v0.85：标记停止，start() 绑定前复查
>>>>>>> 83ddf2c (feat: 流式ASR + Paraformer二次解码 + KWS唤醒词 + 低开销微浮动画)
        if (server != null) try { server.close(); } catch (Exception e) {}
        if (pool != null) pool.shutdownNow();
        releaseResources();
    }

    /** 模型路径：优先用 /data/local/tmp/ 下已有的（测试APK已验证），否则从 assets 复制 */
    private String prepareModel() throws IOException {
        // 优先用 /data/local/tmp/ 下已有的模型（ADB push 的，权限正确）
        String existingPath = "/data/local/tmp/sherpa/models/sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01";
        File existingModel = new File(existingPath, "model.int8.onnx");
        if (existingModel.exists() && existingModel.length() > 1000000) {
            Log.i(TAG, "使用已有模型: " + existingPath);
            // 写热词文件到同目录
            File hwFile = new File(existingPath, "hotwords.txt");
            if (!hwFile.exists()) {
                StringBuilder sb = new StringBuilder();
                for (String w : HOTWORDS) sb.append(w).append("\n");
                writeFile(hwFile, sb.toString().getBytes());
            }
            return existingPath;
        }

        // 回退：从 assets 复制到 app files 目录
<<<<<<< HEAD
=======
        // v0.85：原子替换 —— 先写 .part 临时文件，成功后 rename，避免半文件崩溃
>>>>>>> 83ddf2c (feat: 流式ASR + Paraformer二次解码 + KWS唤醒词 + 低开销微浮动画)
        File dir = new File(ctx.getFilesDir(), "sherpa_model");
        if (!dir.exists()) dir.mkdirs();
        String[] files = {"model.int8.onnx", "bbpe.model", "tokens.txt", "silero_vad.onnx"};
        for (String f : files) {
            File out = new File(dir, f);
            if (!out.exists() || out.length() == 0) {
<<<<<<< HEAD
                Log.i(TAG, "复制 " + f + " from assets");
                copyAsset("sherpa_model/" + f, out);
=======
                Log.i(TAG, "复制 " + f + " from assets（原子替换）");
                copyAssetAtomic("sherpa_model/" + f, out);
>>>>>>> 83ddf2c (feat: 流式ASR + Paraformer二次解码 + KWS唤醒词 + 低开销微浮动画)
            }
        }
        File hwFile2 = new File(dir, "hotwords.txt");
        if (!hwFile2.exists()) {
            StringBuilder sb = new StringBuilder();
            for (String w : HOTWORDS) sb.append(w).append("\n");
            writeFile(hwFile2, sb.toString().getBytes());
        }
        return dir.getAbsolutePath();
    }

<<<<<<< HEAD
    private void copyAsset(String assetPath, File out) throws IOException {
        InputStream in = ctx.getAssets().open(assetPath);
        OutputStream os = new java.io.FileOutputStream(out);
=======
    /** v0.85：原子复制 —— 先写 .part 临时文件，成功后 rename 覆盖目标 */
    private void copyAssetAtomic(String assetPath, File out) throws IOException {
        File tmp = new File(out.getParent(), out.getName() + ".part");
        InputStream in = ctx.getAssets().open(assetPath);
        OutputStream os = new java.io.FileOutputStream(tmp);
>>>>>>> 83ddf2c (feat: 流式ASR + Paraformer二次解码 + KWS唤醒词 + 低开销微浮动画)
        byte[] buf = new byte[8192];
        int n;
        while ((n = in.read(buf)) > 0) os.write(buf, 0, n);
        in.close();
        os.close();
<<<<<<< HEAD
=======
        // 校验非空
        if (tmp.length() == 0) { tmp.delete(); throw new IOException("模型文件为空: " + assetPath); }
        // 原子替换：rename 是原子操作，不会出现半文件
        if (!tmp.renameTo(out)) {
            // rename 失败（跨设备），先删目标再 rename
            out.delete();
            if (!tmp.renameTo(out)) {
                tmp.delete();
                throw new IOException("原子替换失败: " + assetPath);
            }
        }
        Log.i(TAG, "原子替换完成: " + out.getName() + " (" + out.length() + " bytes)");
>>>>>>> 83ddf2c (feat: 流式ASR + Paraformer二次解码 + KWS唤醒词 + 低开销微浮动画)
    }

    private void writeFile(File f, byte[] data) throws IOException {
        OutputStream os = new java.io.FileOutputStream(f);
        os.write(data);
        os.close();
    }

    /** 处理 HTTP 请求 */
    private void handleClient(Socket client) {
        try {
<<<<<<< HEAD
            client.setSoTimeout(10000);
=======
            client.setSoTimeout(30000);  // 流式端点需要更长超时
>>>>>>> 83ddf2c (feat: 流式ASR + Paraformer二次解码 + KWS唤醒词 + 低开销微浮动画)
            InputStream in = client.getInputStream();
            OutputStream out = client.getOutputStream();

            // 读请求行
            String requestLine = readLine(in);
            if (requestLine == null) { client.close(); return; }
            Log.i(TAG, "REQ: " + requestLine);

<<<<<<< HEAD
=======
            String path = requestLine.split(" ")[1];

            // 流式端点：先读完 headers，再直接读 body 到 EOF（不用 chunked 请求体）
            if ("/asr/stream".equals(path)) {
                String hdr;
                while (!(hdr = readLine(in)).isEmpty()) {
                    // 丢弃 headers
                }
                handleASRStream(in, out, client);
                return;
            }

>>>>>>> 83ddf2c (feat: 流式ASR + Paraformer二次解码 + KWS唤醒词 + 低开销微浮动画)
            // 读 headers
            String header;
            int contentLength = 0;
            while (!(header = readLine(in)).isEmpty()) {
                if (header.toLowerCase().startsWith("content-length:")) {
                    contentLength = Integer.parseInt(header.split(":")[1].trim());
                }
            }

            // 读 body
            byte[] body = new byte[contentLength];
            int read = 0;
            while (read < contentLength) {
                int n = in.read(body, read, contentLength - read);
                if (n < 0) break;
                read += n;
            }

<<<<<<< HEAD
            String path = requestLine.split(" ")[1];
=======
>>>>>>> 83ddf2c (feat: 流式ASR + Paraformer二次解码 + KWS唤醒词 + 低开销微浮动画)
            String response;

            if ("GET".equals(requestLine.split(" ")[0]) && "/health".equals(path)) {
                response = "{\"status\":\"ok\"}";
            } else if ("POST".equals(requestLine.split(" ")[0]) && "/asr".equals(path)) {
                response = handleASR(body);
<<<<<<< HEAD
=======
            } else if ("POST".equals(requestLine.split(" ")[0]) && "/asr/paraformer".equals(path)) {
                response = handleParaformer(body);
            } else if ("POST".equals(requestLine.split(" ")[0]) && "/punct".equals(path)) {
                response = handlePunct(body);
            } else if ("POST".equals(requestLine.split(" ")[0]) && "/kws".equals(path)) {
                response = handleKws(body);
>>>>>>> 83ddf2c (feat: 流式ASR + Paraformer二次解码 + KWS唤醒词 + 低开销微浮动画)
            } else if ("POST".equals(requestLine.split(" ")[0]) && "/vad".equals(path)) {
                response = handleVAD(body);
            } else {
                response = "{\"error\":\"unknown\"}";
            }

            byte[] respBytes = response.getBytes("UTF-8");
            out.write(("HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: "
                    + respBytes.length + "\r\nConnection: close\r\n\r\n").getBytes());
            out.write(respBytes);
            out.flush();
            client.close();
        } catch (Exception e) {
            Log.e(TAG, "handleClient: " + e);
            try { client.close(); } catch (Exception ignored) {}
        }
    }

<<<<<<< HEAD
=======
    /** 流式 ASR：边收 PCM 边解码边返回 partial，EOF/超时 时返回 final */
    private void handleASRStream(InputStream in, OutputStream out, Socket client) {
        // 设置读超时：adb forward 不传播 shutdown(SHUT_WR) 的 EOF，
        // 超过 3 秒没新数据就当作客户端发完了
        try { client.setSoTimeout(3000); } catch (Exception e) {}
        try {
            // 先发响应头（chunked transfer encoding）
            out.write(("HTTP/1.1 200 OK\r\n"
                + "Content-Type: application/json\r\n"
                + "Transfer-Encoding: chunked\r\n"
                + "Connection: close\r\n\r\n").getBytes());
            out.flush();

            synchronized (asrLock) {
                if (recognizer == null) recognizer = createRecognizer();

                OnlineStream stream = recognizer.createStream();
                byte[] buf = new byte[3200]; // 100ms of 16kHz 16-bit mono
                int n;
                String lastPartial = "";

                while (true) {
                    try {
                        n = in.read(buf);
                    } catch (java.net.SocketTimeoutException e) {
                        break;  // 超时当作 EOF
                    }
                    if (n <= 0) break;  // EOF
                    short[] samples = new short[n / 2];
                    ByteBuffer bb = ByteBuffer.wrap(buf, 0, n).order(ByteOrder.LITTLE_ENDIAN);
                    for (int i = 0; i < samples.length; i++) samples[i] = bb.getShort();
                    float[] audio = new float[samples.length];
                    for (int i = 0; i < samples.length; i++) audio[i] = samples[i] / 32768.0f;

                    stream.acceptWaveform(audio, SAMPLE_RATE);
                    while (recognizer.isReady(stream)) recognizer.decode(stream);

                    OnlineRecognizerResult r = recognizer.getResult(stream);
                    String text = r.getText();
                    if (text != null && !text.isEmpty() && !text.equals(lastPartial)) {
                        lastPartial = text;
                        writeChunked(out, "{\"partial\":\"" + escapeJson(text) + "\"}");
                    }
                }

                // CTC 末尾补 0.5s 静音冲刷尾字
                float[] tail = new float[SAMPLE_RATE / 2];
                stream.acceptWaveform(tail, SAMPLE_RATE);
                while (recognizer.isReady(stream)) recognizer.decode(stream);

                OnlineRecognizerResult r = recognizer.getResult(stream);
                stream.release();
                String finalText = r.getText() != null ? r.getText() : "";
                Log.i(TAG, "stream final: " + finalText);
                writeChunked(out, "{\"final\":\"" + escapeJson(finalText) + "\"}");
            }
            out.flush();
            client.close();
        } catch (Exception e) {
            Log.e(TAG, "handleASRStream: " + e);
            try { client.close(); } catch (Exception ignored) {}
        }
    }

    /** 写一个 chunked transfer encoding 块 */
    private void writeChunked(OutputStream out, String data) throws IOException {
        byte[] bytes = data.getBytes("UTF-8");
        out.write((Integer.toHexString(bytes.length) + "\r\n").getBytes());
        out.write(bytes);
        out.write("\r\n".getBytes());
        out.flush();
    }

>>>>>>> 83ddf2c (feat: 流式ASR + Paraformer二次解码 + KWS唤醒词 + 低开销微浮动画)
    /** 识别 PCM 音频 */
    private String handleASR(byte[] pcm) {
        synchronized (asrLock) {
        try {
<<<<<<< HEAD
            // 确保 .so 在当前线程可用
            try {
                System.loadLibrary("onnxruntime");
                System.loadLibrary("sherpa-onnx-c-api");
                System.loadLibrary("sherpa-onnx-cxx-api");
                System.loadLibrary("sherpa-onnx-jni");
            } catch (Exception e) {
                Log.e(TAG, "loadLibrary: " + e);
            }
=======
            // v0.85：原生库已在 start() 中加载，此处不再重复 loadLibrary
>>>>>>> 83ddf2c (feat: 流式ASR + Paraformer二次解码 + KWS唤醒词 + 低开销微浮动画)
            if (recognizer == null) {
                recognizer = createRecognizer();
                Log.i(TAG, "识别器已创建");
            }

            // PCM 16-bit -> float[]
            short[] samples = new short[pcm.length / 2];
            ByteBuffer bb = ByteBuffer.wrap(pcm).order(ByteOrder.LITTLE_ENDIAN);
            for (int i = 0; i < samples.length; i++) samples[i] = bb.getShort();

            float[] audio = new float[samples.length];
            for (int i = 0; i < samples.length; i++) audio[i] = samples[i] / 32768.0f;

            // CTC 流式模型末尾必须补一段静音冲刷：音频一停就取结果，
            // 最后一个字还没解码完（实测「成都今天的天」丢尾字）。
            // 0.5s 静音足够让 greedy_search 把尾部 token 吐干净。
            float[] tail = new float[SAMPLE_RATE / 2];
            float[] full = new float[audio.length + tail.length];
            System.arraycopy(audio, 0, full, 0, audio.length);
            System.arraycopy(tail, 0, full, audio.length, tail.length);

            // 分块喂入
            OnlineStream stream = recognizer.createStream();
            int chunkSize = 1600; // 100ms
            for (int i = 0; i < full.length; i += chunkSize) {
                int len = Math.min(chunkSize, full.length - i);
                float[] chunk = new float[len];
                System.arraycopy(full, i, chunk, 0, len);
                stream.acceptWaveform(chunk, SAMPLE_RATE);
                while (recognizer.isReady(stream)) recognizer.decode(stream);
            }

            OnlineRecognizerResult result = recognizer.getResult(stream);
            stream.release();
            Log.i(TAG, "ASR 结果: " + result.getText());
            return "{\"text\":\"" + escapeJson(result.getText()) + "\"}";
        } catch (Exception e) {
            Log.e(TAG, "handleASR: " + e);
            return "{\"error\":\"" + escapeJson(e.toString()) + "\"}";
        }
        }
    }

<<<<<<< HEAD
=======
    /** Paraformer 离线二次解码：更准但更慢，用完整音频重新识别。
     *  按需加载模型，用完即释放，避免与流式模型同时占内存。 */
    private String handleParaformer(byte[] pcm) {
        synchronized (offlineLock) {
        OfflineRecognizer rec = null;
        try {
            rec = createOfflineRecognizer();
            short[] samples = new short[pcm.length / 2];
            ByteBuffer bb = ByteBuffer.wrap(pcm).order(ByteOrder.LITTLE_ENDIAN);
            for (int i = 0; i < samples.length; i++) samples[i] = bb.getShort();
            float[] audio = new float[samples.length];
            for (int i = 0; i < samples.length; i++) audio[i] = samples[i] / 32768.0f;

            OfflineStream stream = rec.createStream();
            stream.acceptWaveform(audio, SAMPLE_RATE);
            rec.decode(stream);
            OfflineRecognizerResult result = rec.getResult(stream);
            stream.release();
            Log.i(TAG, "Paraformer 结果: " + result.getText());
            return "{\"text\":\"" + escapeJson(result.getText()) + "\"}";
        } catch (Exception e) {
            Log.e(TAG, "handleParaformer: " + e);
            return "{\"error\":\"" + escapeJson(e.toString()) + "\"}";
        } finally {
            if (rec != null) rec.release();
        }
        }
    }

    /** 标点恢复：给无标点文本加逗号句号等 */
    private String handlePunct(byte[] body) {
        try {
            String text = new String(body, "UTF-8");
            if (punctuation == null) {
                punctuation = createPunctuation();
                Log.i(TAG, "标点模型已创建");
            }
            String punctuated = punctuation.addPunctuation(text);
            Log.i(TAG, "标点: " + text + " -> " + punctuated);
            return "{\"text\":\"" + escapeJson(punctuated) + "\"}";
        } catch (Exception e) {
            Log.e(TAG, "handlePunct: " + e);
            return "{\"error\":\"" + escapeJson(e.toString()) + "\"}";
        }
    }

    private static final String KWS_DIR =
        "/data/local/tmp/sherpa/models/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01";

    /** KWS 唤醒词检测：喂 PCM，返回命中的关键词 */
    private String handleKws(byte[] pcm) {
        synchronized (kwsLock) {
        try {
            if (kws == null) {
                kws = createKws();
                Log.i(TAG, "KWS 已创建");
            }
            short[] samples = new short[pcm.length / 2];
            ByteBuffer bb = ByteBuffer.wrap(pcm).order(ByteOrder.LITTLE_ENDIAN);
            for (int i = 0; i < samples.length; i++) samples[i] = bb.getShort();
            float[] audio = new float[samples.length];
            for (int i = 0; i < samples.length; i++) audio[i] = samples[i] / 32768.0f;

            OnlineStream stream = kws.createStream();
            // 分块喂入（每块 100ms）
            int chunkSize = 1600;
            for (int i = 0; i < audio.length; i += chunkSize) {
                int len = Math.min(chunkSize, audio.length - i);
                float[] chunk = new float[len];
                System.arraycopy(audio, i, chunk, 0, len);
                stream.acceptWaveform(chunk, SAMPLE_RATE);
                while (kws.isReady(stream)) kws.decode(stream);
            }
            KeywordSpotterResult result = kws.getResult(stream);
            stream.release();
            String keyword = result.getKeyword();
            Log.i(TAG, "KWS 结果: " + keyword);
            return "{\"keyword\":\"" + escapeJson(keyword) + "\"}";
        } catch (Exception e) {
            Log.e(TAG, "handleKws: " + e);
            return "{\"error\":\"" + escapeJson(e.toString()) + "\"}";
        }
        }
    }

    /** 创建 KWS 唤醒词检测器 */
    private KeywordSpotter createKws() {
        String encoder = KWS_DIR + "/encoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx";
        String decoder = KWS_DIR + "/decoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx";
        String joiner = KWS_DIR + "/joiner-epoch-12-avg-2-chunk-16-left-64.int8.onnx";
        String tokens = KWS_DIR + "/tokens.txt";
        String keywords = KWS_DIR + "/keywords.txt";
        Log.i(TAG, "创建 KWS: encoder=" + new File(encoder).exists()
            + " keywords=" + new File(keywords).exists());

        com.k2fsa.sherpa.onnx.OnlineTransducerModelConfig transducer =
                com.k2fsa.sherpa.onnx.OnlineTransducerModelConfig.builder()
                .setEncoder(encoder)
                .setDecoder(decoder)
                .setJoiner(joiner)
                .build();
        com.k2fsa.sherpa.onnx.OnlineModelConfig mc =
                com.k2fsa.sherpa.onnx.OnlineModelConfig.builder()
                .setTransducer(transducer)
                .setTokens(tokens)
                .setNumThreads(1)
                .setDebug(false)
                .build();
        KeywordSpotterConfig cfg = KeywordSpotterConfig.builder()
                .setOnlineModelConfig(mc)
                .setKeywordsFile(keywords)
                .setKeywordsScore(2.0f)
                .setKeywordsThreshold(0.25f)
                .setNumTrailingBlanks(2)
                .build();
        return new KeywordSpotter(cfg);
    }

>>>>>>> 83ddf2c (feat: 流式ASR + Paraformer二次解码 + KWS唤醒词 + 低开销微浮动画)
    /** VAD 切段 */
    private String handleVAD(byte[] pcm) {
        try {
            if (vad == null) {
                vad = createVad();
                Log.i(TAG, "VAD 已创建");
            }

            short[] samples = new short[pcm.length / 2];
            ByteBuffer bb = ByteBuffer.wrap(pcm).order(ByteOrder.LITTLE_ENDIAN);
            for (int i = 0; i < samples.length; i++) samples[i] = bb.getShort();

            float[] audio = new float[samples.length];
            for (int i = 0; i < samples.length; i++) audio[i] = samples[i] / 32768.0f;

            vad.acceptWaveform(audio);
            // 收集所有语音段
            StringBuilder segs = new StringBuilder("[");
            boolean first = true;
            while (!vad.empty()) {
                com.k2fsa.sherpa.onnx.SpeechSegment seg = vad.front();
                if (!first) segs.append(",");
                first = false;
                segs.append("{\"start\":").append(seg.getStart())
                    .append(",\"samples\":").append(seg.getSamples().length).append("}");
                vad.pop();
            }
            segs.append("]");
            return "{\"segments\":" + segs.toString() + "}";
        } catch (Exception e) {
            Log.e(TAG, "handleVAD: " + e);
            return "{\"error\":\"" + escapeJson(e.toString()) + "\"}";
        }
    }

    private OnlineRecognizer createRecognizer() {
        String modelPath = modelDir + "/model.int8.onnx";
        String tokensPath = modelDir + "/tokens.txt";
        Log.i(TAG, "创建识别器: model=" + modelPath + " exists=" + new File(modelPath).exists()
            + " size=" + new File(modelPath).length());
        Log.i(TAG, "tokens=" + tokensPath + " exists=" + new File(tokensPath).exists());

<<<<<<< HEAD
        // 热词文件写到 App 自有 cache 目录（一定有写权限）
        File hwFile = new File(ctx.getCacheDir(), "hotwords.txt");
=======
        // 热词文件写到模型目录（识别器从这里读）
        File hwFile = new File(modelDir, "hotwords.txt");
>>>>>>> 83ddf2c (feat: 流式ASR + Paraformer二次解码 + KWS唤醒词 + 低开销微浮动画)
        if (!hwFile.exists()) {
            StringBuilder sb = new StringBuilder();
            for (String w : HOTWORDS) sb.append(w).append("\n");
            try { writeFile(hwFile, sb.toString().getBytes()); }
            catch (IOException e) { Log.e(TAG, "写热词失败: " + e); }
        }
        Log.i(TAG, "hotwords=" + hwFile.getAbsolutePath() + " exists=" + hwFile.exists());

        OnlineZipformer2CtcModelConfig ctc = OnlineZipformer2CtcModelConfig.builder()
                .setModel(modelPath)
                .build();
        OnlineModelConfig mc = OnlineModelConfig.builder()
                .setZipformer2Ctc(ctc)
                .setTokens(tokensPath)
                .setNumThreads(1)
                .setDebug(false)
                .build();
        OnlineRecognizerConfig cfg = OnlineRecognizerConfig.builder()
                .setOnlineModelConfig(mc)
<<<<<<< HEAD
=======
                // greedy_search 最快（~1.7s），热词后处理在 Python 端做
>>>>>>> 83ddf2c (feat: 流式ASR + Paraformer二次解码 + KWS唤醒词 + 低开销微浮动画)
                .setDecodingMethod("greedy_search")
                .setEnableEndpoint(false)
                .build();
        return new OnlineRecognizer(cfg);
    }

    private Vad createVad() {
        SileroVadModelConfig silero = SileroVadModelConfig.builder()
                .setModel(modelDir + "/silero_vad.onnx")
                .setThreshold(0.5f)
                .setMinSilenceDuration(0.45f)
                .setMinSpeechDuration(0.25f)
                .setWindowSize(512)
                .setMaxSpeechDuration(5.0f)
                .build();
        VadModelConfig cfg = VadModelConfig.builder()
                .setSileroVadModelConfig(silero)
                .setSampleRate(SAMPLE_RATE)
                .setNumThreads(1)
                .setDebug(false)
                .setProvider("cpu")
                .build();
        return new Vad(cfg);
    }

<<<<<<< HEAD
    private void releaseResources() {
        if (recognizer != null) { recognizer.release(); recognizer = null; }
        if (vad != null) { vad.release(); vad = null; }
=======
    private static final String PARAFORMER_DIR =
        "/data/local/tmp/sherpa/models/sherpa-onnx-paraformer-zh-int8-2025-10-07";
    private static final String PUNCT_DIR =
        "/data/local/tmp/sherpa/models/sherpa-onnx-punct-ct-transformer-zh-en-vocab272727-2024-04-12";

    /** Paraformer 离线识别器 */
    private OfflineRecognizer createOfflineRecognizer() {
        String modelPath = PARAFORMER_DIR + "/model.int8.onnx";
        String tokensPath = PARAFORMER_DIR + "/tokens.txt";
        Log.i(TAG, "创建 Paraformer: model=" + modelPath + " exists=" + new File(modelPath).exists());

        OfflineParaformerModelConfig paraformer = OfflineParaformerModelConfig.builder()
                .setModel(modelPath)
                .build();
        OfflineModelConfig mc = OfflineModelConfig.builder()
                .setParaformer(paraformer)
                .setTokens(tokensPath)
                .setNumThreads(1)
                .setDebug(false)
                .setProvider("cpu")
                .build();
        OfflineRecognizerConfig cfg = OfflineRecognizerConfig.builder()
                .setOfflineModelConfig(mc)
                .setDecodingMethod("greedy_search")
                .build();
        return new OfflineRecognizer(cfg);
    }

    /** 标点模型 */
    private OfflinePunctuation createPunctuation() {
        String modelPath = PUNCT_DIR + "/model.onnx";
        Log.i(TAG, "创建标点模型: " + modelPath + " exists=" + new File(modelPath).exists());

        OfflinePunctuationModelConfig mc = OfflinePunctuationModelConfig.builder()
                .setCtTransformer(modelPath)
                .setNumThreads(1)
                .setDebug(false)
                .setProvider("cpu")
                .build();
        OfflinePunctuationConfig cfg = OfflinePunctuationConfig.builder()
                .setModel(mc)
                .build();
        return new OfflinePunctuation(cfg);
    }

    private void releaseResources() {
        if (recognizer != null) { recognizer.release(); recognizer = null; }
        if (vad != null) { vad.release(); vad = null; }
        if (punctuation != null) { punctuation.release(); punctuation = null; }
        if (kws != null) { kws.release(); kws = null; }
>>>>>>> 83ddf2c (feat: 流式ASR + Paraformer二次解码 + KWS唤醒词 + 低开销微浮动画)
    }

    private static String readLine(InputStream in) throws IOException {
        ByteArrayOutputStream baos = new ByteArrayOutputStream();
        int c;
        while ((c = in.read()) != -1) {
            if (c == '\r') continue;
            if (c == '\n') break;
            baos.write(c);
        }
        if (baos.size() == 0 && c == -1) return null;
        return new String(baos.toByteArray(), "UTF-8");
    }

    private static String escapeJson(String s) {
        if (s == null) return "";
        return s.replace("\\", "\\\\").replace("\"", "\\\"")
                .replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t");
    }
}
