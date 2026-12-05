package com.dafeiyu.home;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.database.ContentObserver;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.media.AudioManager;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

public class MainActivity extends Activity {
    private WebView web;
    private AudioManager am;
    private SherpaASRService sherpaSvc;
    private View backOverlay;
    private WindowManager winMgr;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        am = (AudioManager) getSystemService(Context.AUDIO_SERVICE);

        // 先加载 sherpa 原生库，再创建服务（避免类加载时 native 链接崩溃）
        try {
            System.loadLibrary("onnxruntime");
            System.loadLibrary("sherpa-onnx-c-api");
            System.loadLibrary("sherpa-onnx-cxx-api");
            System.loadLibrary("sherpa-onnx-jni");
            android.util.Log.i("DFY", "sherpa .so 加载成功");
        } catch (Throwable e) {
            android.util.Log.e("DFY", "sherpa .so 加载失败: " + e);
        }

        // 启动原生 sherpa-onnx ASR 服务（端口 8898）
        sherpaSvc = new SherpaASRService(this);
        new Thread(new Runnable() {
            public void run() {
                sherpaSvc.start();
            }
        }).start();

        // 打开 WebView 远程调试：出问题能直接连上去看真实状态
        WebView.setWebContentsDebuggingEnabled(true);
        watchVolume();

        // 不再常亮：10 分钟没人碰就按系统息屏超时熄屏（语音服务另靠
        // /sys/power/wake_lock 保持麦克风不中断，唤醒了会自己把屏幕点亮）
        getWindow().setStatusBarColor(Color.TRANSPARENT);
        // 窗口背景透明，由 HTML body/stage 控制（fish 浅色 / sage 深色），
        // 避免状态栏区域透出固定色造成白线

        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#E9F5FF"));

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(true);
        s.setAllowContentAccess(true);
        // 安全：关闭跨文件和跨域访问（v0.85 加固）
        // 之前 setAllowFileAccessFromFileURLs(true) + setAllowUniversalAccessFromFileURLs(true)
        // 允许任何 file:// 页面读取任意本地文件，存在 XSS 风险
        s.setAllowFileAccessFromFileURLs(false);
        s.setAllowUniversalAccessFromFileURLs(false);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setCacheMode(WebSettings.LOAD_NO_CACHE);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);

        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageFinished(WebView v, String u) {
                if (getIntent() != null && getIntent().getBooleanExtra("test", false)) {
                    v.evaluateJavascript("setTimeout(function(){ micTurn(); }, 2000);", null);
                }
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onConsoleMessage(android.webkit.ConsoleMessage m) {
                android.util.Log.i("DFY", m.message() + " @" + m.lineNumber());
                return true;
            }
        });

        setContentView(web);
        // HTML 滑块直调 Java 系统 API（绕过 HTTP→Python→subprocess 整条链路，
        // 响应从 230ms 降到 <5ms）
        web.addJavascriptInterface(this, "Android");
        hideSystemUi();
        // 安全（v0.85）：只加载本地 asset，不再从 Intent 读 url（防注入）
        web.loadUrl("file:///android_asset/index.html");
    }

    private void hideSystemUi() {
        getWindow().getDecorView().setSystemUiVisibility(
                View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_FULLSCREEN
                | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY);
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) {
            hideSystemUi();
            hideBackOverlay();
        }
    }

    @Override
    public void onBackPressed() {
        // 作为桌面时不响应返回，避免退出
    }

    // 安全（v0.85）：移除 onNewIntent 任意 URL 加载
    // 之前允许 adb 发 Intent 加载任意 URL（含 javascript:），存在注入风险
    // 调试改用 WebView.setWebContentsDebuggingEnabled(true) + CDP

    /**
     * 盯着音量设置项，一变就把当前音量推给界面自己画条。
     * 为什么不靠 dispatchKeyEvent：本机固件没有 SystemUI，音量键在
     * PhoneWindowManager 那一层就被吃掉了，实测按键确实把系统音量从 5 调到 6，
     * 但 Activity 的 dispatchKeyEvent 一次都没进来，界面自然没反应。
     * 改用 ContentObserver 后，不管音量是按键、adb 注入还是别的应用改的，都能弹条。
     */
    private void watchVolume() {
        try {
            getContentResolver().registerContentObserver(
                    Settings.System.CONTENT_URI, true,
                    new ContentObserver(new Handler(Looper.getMainLooper())) {
                        @Override
                        public void onChange(boolean self) {
                            pushVolume();
                        }
                    });
        } catch (Exception e) {
            android.util.Log.i("DFY", "watchVolume 失败: " + e);
        }
    }

    /**
     * 本机固件没有 SystemUI，按音量键既不弹条、音量也不一定能变（实测：按键被应用消费后
     * 系统就不再兜底处理）。所以这里自己调音量、自己画条。
     */
    /** 上一次上报活动的时间：手一直点也别每秒都发请求 */
    private long lastPoke = 0;
    /** 单线程复用：避免每次 poke() 都 new Thread + HttpURLConnection */
    private final java.util.concurrent.ScheduledExecutorService pokeExecutor =
        java.util.concurrent.Executors.newSingleThreadScheduledExecutor();

    /**
     * 告诉语音服务「有人在操作」，用来重置 10 分钟息屏倒计时。
     * 熄屏由服务端做（它有 root，能注入 POWER 键），这里只负责报点。
     */
    private void poke() {
        long now = System.currentTimeMillis();
        if (now - lastPoke < 10000) return;
        lastPoke = now;
        pokeExecutor.execute(new Runnable() {
            public void run() {
                java.net.HttpURLConnection c = null;
                try {
                    c = (java.net.HttpURLConnection)
                            new java.net.URL("http://127.0.0.1:8899/api/activity").openConnection();
                    c.setRequestMethod("POST");
                    c.setDoOutput(true);
                    c.setConnectTimeout(1500);
                    c.setReadTimeout(1500);
                    c.getOutputStream().write("{}".getBytes());
                    c.getResponseCode();
                } catch (Exception e) {
                    // 服务没起来也不影响界面
                } finally {
                    if (c != null) c.disconnect();
                }
            }
        });
    }

    // ---- HTML 滑块直调系统 API（@JavascriptInterface 桥接）----
    // 绕过 HTTP→Python→subprocess 整条链路，响应 <5ms

    /** 音量直调：HTML 滑块 → Java AudioManager.setStreamVolume，零 HTTP 往返 */
    @JavascriptInterface
    public void setVolumeDirect(int vol) {
        if (am == null) return;
        try {
            am.setStreamVolume(AudioManager.STREAM_MUSIC, vol, 0);
        } catch (Exception e) {
            android.util.Log.e("DFY", "setVolumeDirect err: " + e);
        }
    }

    /** 亮度直调：HTML 滑块 → Java Settings.System.putInt，零 HTTP 往返 */
    @JavascriptInterface
    public void setBrightnessDirect(float adj) {
        try {
            int bright = Math.round((adj + 1) / 2 * 255);
            // 切手动模式（自动模式传感器接管，adj 无感）
            Settings.System.putInt(getContentResolver(),
                Settings.System.SCREEN_BRIGHTNESS_MODE,
                Settings.System.SCREEN_BRIGHTNESS_MODE_MANUAL);
            Settings.System.putInt(getContentResolver(),
                Settings.System.SCREEN_BRIGHTNESS, bright);
        } catch (Exception e) {
            android.util.Log.e("DFY", "setBrightnessDirect err: " + e);
        }
    }

    // 安全（v0.85）：移除 rebootDevice / shutdownDevice @JavascriptInterface 桥接
    // 原因：前端 XSS 可直接调用 Java Runtime.exec("reboot") 重启/关机设备
    // 重启/关机改走 HTTP→Python→subprocess（需服务端鉴权），不再暴露给 JS

    /** 打开 Android 系统设置（WiFi/蓝牙/关于等） */
    @JavascriptInterface
    public void openSystemSettings() {
        android.util.Log.i("DFY", "openSystemSettings called");
        try {
            startActivity(new android.content.Intent(
                android.provider.Settings.ACTION_SETTINGS));
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    showBackOverlay();
                    android.util.Log.i("DFY", "showBackOverlay done");
                }
            });
        } catch (Exception e) {
            android.util.Log.e("DFY", "openSystemSettings err: " + e);
        }
    }

    /** 悬浮返回按钮：仅在打开系统设置后显示，App 回到前台自动隐藏 */
    private void showBackOverlay() {
        if (backOverlay != null) return;
        try {
            winMgr = (WindowManager) getSystemService(Context.WINDOW_SERVICE);
            backOverlay = new View(this);
            GradientDrawable bg = new GradientDrawable(
                GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{Color.parseColor("#4A7CA3"), Color.parseColor("#3A6A93")});
            bg.setCornerRadius(28);
            backOverlay.setBackground(bg);
            backOverlay.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    android.util.Log.i("DFY", "backOverlay onClick");
                    // 大肥鱼是 HOME launcher，发 HOME intent 拉回前台
                    Intent i = new Intent(Intent.ACTION_MAIN);
                    i.addCategory(Intent.CATEGORY_HOME);
                    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    startActivity(i);
                    // 延迟隐藏 overlay：等 App 回到前台后再移除
                    backOverlay.postDelayed(new Runnable() {
                        @Override
                        public void run() { hideBackOverlay(); }
                    }, 500);
                }
            });
            WindowManager.LayoutParams lp = new WindowManager.LayoutParams(
                120, 120, WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                        | WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
                android.graphics.PixelFormat.TRANSLUCENT);
            lp.gravity = Gravity.RIGHT | Gravity.CENTER_VERTICAL;
            lp.x = 20;
            lp.y = 0;
            winMgr.addView(backOverlay, lp);
            android.util.Log.i("DFY", "backOverlay shown");
        } catch (Exception e) {
            android.util.Log.e("DFY", "showBackOverlay failed: " + e);
        }
    }

    private void hideBackOverlay() {
        if (backOverlay != null && winMgr != null) {
            winMgr.removeView(backOverlay);
            backOverlay = null;
        }
    }

    /** 读真实系统音量：直调 AudioManager，绕过 HTTP→Python→media volume --get */
    @JavascriptInterface
    public int getVolume() {
        if (am == null) return -1;
        try {
            return am.getStreamVolume(AudioManager.STREAM_MUSIC);
        } catch (Exception e) {
            return -1;
        }
    }

    /** 读系统监控数据：直读 /proc，绕过 HTTP→Python 整条链路 */
    @JavascriptInterface
    public String getMonitor() {
        try {
            return readMonitorJson();
        } catch (Exception e) {
            return "{}";
        }
    }

    private static long[] prevCpu = null;  // [total, idle]

    private String readMonitorJson() {
        StringBuilder sb = new StringBuilder("{");
        // CPU：两次 /proc/stat 差值
        try {
            java.io.BufferedReader br = new java.io.BufferedReader(
                new java.io.FileReader("/proc/stat"));
            String line = br.readLine();
            br.close();
            if (line != null) {
                String[] parts = line.split("\\s+");
                long[] vals = new long[8];
                for (int i = 0; i < 8 && i + 1 < parts.length; i++)
                    vals[i] = Long.parseLong(parts[i + 1]);
                long idle = vals[3] + (vals.length > 4 ? vals[4] : 0);
                long total = 0;
                for (long v : vals) total += v;
                Float cpu = null;
                if (prevCpu != null && total > prevCpu[0]) {
                    long dt = total - prevCpu[0], di = idle - prevCpu[1];
                    cpu = dt > 0 ? Math.round(100f * (dt - di) / dt * 10) / 10f : 0f;
                }
                prevCpu = new long[]{total, idle};
                if (cpu != null)
                    sb.append("\"cpu\":").append(cpu).append(",");
            }
        } catch (Exception e) {}
        // RAM
        try {
            java.io.BufferedReader br = new java.io.BufferedReader(
                new java.io.FileReader("/proc/meminfo"));
            long memTotal = 0, memAvail = 0;
            String l;
            while ((l = br.readLine()) != null) {
                if (l.startsWith("MemTotal:")) memTotal = Long.parseLong(l.split("\\s+")[1]);
                else if (l.startsWith("MemAvailable:")) memAvail = Long.parseLong(l.split("\\s+")[1]);
            }
            br.close();
            if (memTotal > 0) {
                long used = memTotal - memAvail;
                int pct = memTotal > 0 ? (int)(used * 100 / memTotal) : 0;
                sb.append("\"ram\":{\"used\":").append(used / 1024)
                  .append(",\"total\":").append(memTotal / 1024)
                  .append(",\"pct\":").append(pct).append("},");
            }
        } catch (Exception e) {}
        // 磁盘
        try {
            android.os.StatFs sf = new android.os.StatFs("/data");
            long bsize = sf.getBlockSizeLong();
            long total = sf.getBlockCountLong() * bsize;
            long avail = sf.getAvailableBlocksLong() * bsize;
            long used = total - avail;
            int pct = total > 0 ? (int)(used * 100 / total) : 0;
            sb.append("\"disk\":{\"used\":").append(used / 1073741824.0)
              .append(",\"total\":").append(total / 1073741824.0)
              .append(",\"pct\":").append(pct).append("},");
        } catch (Exception e) {}
        // 电池
        try {
            java.io.BufferedReader br = new java.io.BufferedReader(
                new java.io.FileReader("/sys/class/power_supply/battery/capacity"));
            String cap = br.readLine();
            br.close();
            if (cap != null) {
                int b = Integer.parseInt(cap.trim());
                sb.append("\"battery\":").append(b).append(",");
            }
        } catch (Exception e) {}
        // 温度
        try {
            java.io.File tz = new java.io.File("/sys/class/thermal/thermal_zone0");
            if (tz.exists()) {
                java.io.BufferedReader br = new java.io.BufferedReader(
                    new java.io.FileReader(tz.getPath() + "/temp"));
                String t = br.readLine();
                br.close();
                if (t != null) {
                    int milli = Integer.parseInt(t.trim());
                    sb.append("\"temp\":").append(milli / 1000.0).append(",");
                }
            }
        } catch (Exception e) {}
        // 运行时间
        try {
            java.io.BufferedReader br = new java.io.BufferedReader(
                new java.io.FileReader("/proc/uptime"));
            String u = br.readLine();
            br.close();
            if (u != null) {
                double up = Double.parseDouble(u.split("\\s+")[0]);
                sb.append("\"uptime\":").append((int)up).append("}");
            }
        } catch (Exception e) {}
        // 去掉尾逗号再闭合（uptime 成功时已自带 }，失败时可能有尾逗号）
        String json = sb.toString();
        if (json.endsWith(",}")) json = json.substring(0, json.length() - 1) + "}";
        else if (json.endsWith(",{")) json = json.substring(0, json.length() - 1);
        else if (json.endsWith("{")) json = "{}";
        return json;
    }

    /** 播放 TTS MP3 文件：用 Android MediaPlayer，绕过 tinyplay 只支持 WAV 的限制 */
    @JavascriptInterface
    public void playTTS(String path) {
        try {
            android.media.MediaPlayer mp = new android.media.MediaPlayer();
            mp.setDataSource(path);
            mp.prepare();
            mp.start();
            // 播放完毕自动释放（用 OnCompletionListener）
            mp.setOnCompletionListener(new android.media.MediaPlayer.OnCompletionListener() {
                public void onCompletion(android.media.MediaPlayer m) {
                    m.release();
                }
            });
        } catch (Exception e) {
            android.util.Log.e("DFY", "playTTS err: " + e);
        }
    }

    @Override
    public boolean dispatchTouchEvent(MotionEvent ev) {
        if (ev.getAction() == MotionEvent.ACTION_DOWN) poke();
        return super.dispatchTouchEvent(ev);
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent e) {
        int k = e.getKeyCode();
        if (e.getAction() == KeyEvent.ACTION_DOWN) {
            poke();
            android.util.Log.i("DFY", "key " + k + " (" + KeyEvent.keyCodeToString(k) + ")");
        }
        if (k == KeyEvent.KEYCODE_VOLUME_UP || k == KeyEvent.KEYCODE_VOLUME_DOWN) {
            if (e.getAction() == KeyEvent.ACTION_DOWN) {
                adjustVolume(k == KeyEvent.KEYCODE_VOLUME_UP);
            }
            return true;
        }
        if (k == KeyEvent.KEYCODE_VOLUME_MUTE) {
            if (e.getAction() == KeyEvent.ACTION_DOWN) {
                toggleMute();
            }
            return true;
        }
        return super.dispatchKeyEvent(e);
    }

    private void adjustVolume(boolean up) {
        if (am == null) return;
        am.adjustStreamVolume(AudioManager.STREAM_MUSIC,
                up ? AudioManager.ADJUST_RAISE : AudioManager.ADJUST_LOWER, 0);
        pushVolume();
    }

    private void toggleMute() {
        if (am == null) return;
        boolean muted = am.isStreamMute(AudioManager.STREAM_MUSIC);
        am.adjustStreamVolume(AudioManager.STREAM_MUSIC,
                muted ? AudioManager.ADJUST_UNMUTE : AudioManager.ADJUST_MUTE, 0);
        pushVolume();
    }

    private void pushVolume() {
        if (am == null || web == null) return;
        int cur = am.getStreamVolume(AudioManager.STREAM_MUSIC);
        int max = am.getStreamMaxVolume(AudioManager.STREAM_MUSIC);
        boolean muted = am.isStreamMute(AudioManager.STREAM_MUSIC);
        web.evaluateJavascript("window.onVolume&&window.onVolume(" + cur + "," + max
                + "," + muted + ")", null);
    }

    @Override
    protected void onResume() {
        super.onResume();
        hideSystemUi();
        if (web != null) web.onResume();
    }

    @Override
    protected void onPause() {
        if (web != null) web.onPause();
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        if (web != null) {
            web.loadUrl("about:blank");
            web.destroy();
            web = null;
        }
        super.onDestroy();
    }
}
