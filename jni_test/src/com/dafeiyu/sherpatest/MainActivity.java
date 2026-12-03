package com.dafeiyu.sherpatest;
import android.app.Activity;
import android.os.Bundle;
import android.widget.TextView;
import android.util.Log;
import com.k2fsa.sherpa.onnx.*;
import java.io.*;

public class MainActivity extends Activity {
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        TextView tv = new TextView(this);
        tv.setTextSize(15);
        setContentView(tv);
        StringBuilder sb = new StringBuilder("sherpa 识别测试\n");
        try {
            // 加载库
            System.loadLibrary("onnxruntime");
            System.loadLibrary("sherpa-onnx-c-api");
            System.loadLibrary("sherpa-onnx-cxx-api");
            System.loadLibrary("sherpa-onnx-jni");
            sb.append("库加载 OK\n");

            // 模型路径：设备本地目录
            String modelDir = "/data/local/tmp/sherpa/models/sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01";
            String model = modelDir + "/model.int8.onnx";
            String tokens = modelDir + "/tokens.txt";

            // 构造 CTC 配置
            OnlineZipformer2CtcModelConfig ctc = OnlineZipformer2CtcModelConfig.builder()
                .setModel(model).build();
            OnlineModelConfig mc = OnlineModelConfig.builder()
                .setZipformer2Ctc(ctc)
                .setTokens(tokens)
                .setNumThreads(1)
                .setDebug(false)
                .build();
            OnlineRecognizerConfig cfg = OnlineRecognizerConfig.builder()
                .setOnlineModelConfig(mc)
                .setDecodingMethod("greedy_search")
                .setEnableEndpoint(false)
                .build();
            OnlineRecognizer rec = new OnlineRecognizer(cfg);
            sb.append("识别器创建 OK\n");

            // 读测试 wav（跳过44字节头）
            byte[] wav = readAsset("test.wav");
            short[] samples = new short[(wav.length - 44) / 2];
            java.nio.ByteBuffer bb = java.nio.ByteBuffer.wrap(wav, 44, wav.length - 44).order(java.nio.ByteOrder.LITTLE_ENDIAN);
            for (int i = 0; i < samples.length; i++) samples[i] = bb.getShort();
            sb.append("音频采样 ").append(samples.length).append("\n");

            // 分块喂入识别
            OnlineStream stream = rec.createStream();
            int chunk = 1600; // 100ms
            for (int i = 0; i < samples.length; i += chunk) {
                int len = Math.min(chunk, samples.length - i);
                float[] buf = new float[len];
                for (int j = 0; j < len; j++) buf[j] = samples[i + j] / 32768.0f;
                stream.acceptWaveform(buf, 16000);
                while (rec.isReady(stream)) rec.decode(stream);
            }
            while (rec.isReady(stream)) rec.decode(stream);
            OnlineRecognizerResult r = rec.getResult(stream);
            sb.append("识别结果: [").append(r.getText()).append("]\n");
            Log.i("SHERPATEST", "RESULT=" + r.getText());
        } catch (Throwable e) {
            sb.append("ERROR: ").append(e.toString()).append("\n");
            Log.e("SHERPATEST", "ERR " + e);
        }
        tv.setText(sb.toString());
    }
    private byte[] readAsset(String name) throws IOException {
        InputStream in = getAssets().open(name);
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] b = new byte[8192]; int n;
        while ((n = in.read(b)) > 0) out.write(b, 0, n);
        in.close();
        return out.toByteArray();
    }
}
