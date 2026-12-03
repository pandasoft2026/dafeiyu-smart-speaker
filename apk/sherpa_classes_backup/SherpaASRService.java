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

    // 识别器和 VAD，按需创建
    private OnlineRecognizer recognizer;
    private Vad vad;
    private String modelDir;

    // 热词文件
    private static final String[] HOTWORDS = {
        "闹钟", "备忘", "提醒", "日程", "肥鱼", "梁圣",
        "大肥鱼", "设置", "查看", "播放", "暂停", "停止",
        "今天", "明天", "昨天", "时间", "几点", "分钟",
        "天气", "新闻", "音乐", "故事", "笑话", "百科",
    };

    public SherpaASRService(Context context) {
        this.ctx = context;
    }

    /** 启动服务（异步） */
    public void start() {
        new Thread(() -> {
            try {
                modelDir = prepareModel();
                Log.i(TAG, "模型就绪: " + modelDir);
                server = new ServerSocket(PORT);
                running = true;
                pool = Executors.newFixedThreadPool(2);
                Log.i(TAG, "HTTP 服务监听 " + PORT);
                while (running) {
                    try {
                        Socket client = server.accept();
                        pool.submit(() -> handleClient(client));
                    } catch (Exception e) {
                        if (running) Log.e(TAG, "accept 失败: " + e);
                    }
                }
            } catch (Exception e) {
                Log.e(TAG, "启动失败: " + e);
            }
        }, "sherpa-svc").start();
    }

    public void stop() {
        running = false;
        if (server != null) try { server.close(); } catch (Exception e) {}
        if (pool != null) pool.shutdownNow();
        releaseResources();
    }

    /** 首次运行时把模型从 assets 复制到 app files 目录 */
    private String prepareModel() throws IOException {
        File dir = new File(ctx.getFilesDir(), "sherpa_model");
        if (!dir.exists()) dir.mkdirs();

        String[] files = {"model.int8.onnx", "bbpe.model", "tokens.txt", "silero_vad.onnx"};
        for (String f : files) {
            File out = new File(dir, f);
            if (!out.exists() || out.length() == 0) {
                Log.i(TAG, "复制 " + f + " from assets");
                copyAsset("sherpa_model/" + f, out);
            }
        }

        // 写热词文件
        File hwFile = new File(dir, "hotwords.txt");
        if (!hwFile.exists()) {
            StringBuilder sb = new StringBuilder();
            for (String w : HOTWORDS) sb.append(w).append("\n");
            writeFile(hwFile, sb.toString().getBytes());
        }

        return dir.getAbsolutePath();
    }

    private void copyAsset(String assetPath, File out) throws IOException {
        InputStream in = ctx.getAssets().open(assetPath);
        OutputStream os = new java.io.FileOutputStream(out);
        byte[] buf = new byte[8192];
        int n;
        while ((n = in.read(buf)) > 0) os.write(buf, 0, n);
        in.close();
        os.close();
    }

    private void writeFile(File f, byte[] data) throws IOException {
        OutputStream os = new java.io.FileOutputStream(f);
        os.write(data);
        os.close();
    }

    /** 处理 HTTP 请求 */
    private void handleClient(Socket client) {
        try {
            client.setSoTimeout(10000);
            InputStream in = client.getInputStream();
            OutputStream out = client.getOutputStream();

            // 读请求行
            String requestLine = readLine(in);
            if (requestLine == null) { client.close(); return; }
            Log.i(TAG, "REQ: " + requestLine);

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

            String path = requestLine.split(" ")[1];
            String response;

            if ("GET".equals(requestLine.split(" ")[0]) && "/health".equals(path)) {
                response = "{\"status\":\"ok\"}";
            } else if ("POST".equals(requestLine.split(" ")[0]) && "/asr".equals(path)) {
                response = handleASR(body);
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

    /** 识别 PCM 音频 */
    private String handleASR(byte[] pcm) {
        try {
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

            // 分块喂入
            OnlineStream stream = recognizer.createStream();
            int chunkSize = 1600; // 100ms
            for (int i = 0; i < audio.length; i += chunkSize) {
                int len = Math.min(chunkSize, audio.length - i);
                float[] chunk = new float[len];
                System.arraycopy(audio, i, chunk, 0, len);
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
        OnlineZipformer2CtcModelConfig ctc = OnlineZipformer2CtcModelConfig.builder()
                .setModel(modelDir + "/model.int8.onnx")
                .build();
        OnlineModelConfig mc = OnlineModelConfig.builder()
                .setZipformer2Ctc(ctc)
                .setTokens(modelDir + "/tokens.txt")
                .setNumThreads(1)
                .setDebug(false)
                .build();
        OnlineRecognizerConfig cfg = OnlineRecognizerConfig.builder()
                .setOnlineModelConfig(mc)
                .setDecodingMethod("greedy_search")
                .setEnableEndpoint(false)
                .setHotwordsFile(modelDir + "/hotwords.txt")
                .setHotwordsScore(1.5f)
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

    private void releaseResources() {
        if (recognizer != null) { recognizer.release(); recognizer = null; }
        if (vad != null) { vad.release(); vad = null; }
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
