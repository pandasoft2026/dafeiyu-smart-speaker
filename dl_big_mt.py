# -*- coding: utf-8 -*-
"""8线程分段下载 Vosk 大模型（从已下载位置续传），验证校验后合并。"""
import os
import threading
import time
import urllib.request

URL = "https://alphacephei.com/vosk/models/vosk-model-cn-0.22.zip"
OUT = "vosk_big.zip"
TOTAL = 1358736686
NTHREAD = 8
CHUNK = 1024 * 1024          # 每段 1MB
have = os.path.getsize(OUT)
remain = TOTAL - have
print("现有 %.1fMB，剩余 %.1fMB，%d线程" % (have / 1048576, remain / 1048576, NTHREAD), flush=True)

# 把剩余部分切成 NTHREAD 份，每份独立写到临时文件
per = (remain // NTHREAD // CHUNK) * CHUNK     # 对齐到 CHUNK
bounds = []
for i in range(NTHREAD):
    s = have + i * per
    e = have + (i + 1) * per if i < NTHREAD - 1 else TOTAL
    bounds.append((s, e))

parts = [None] * NTHREAD
lock = threading.Lock()
done = [0]


def worker(i):
    s, e = bounds[i]
    tmp = "%s.part%d" % (OUT, i)
    # 断点：若临时文件已存在，从已有长度接着下
    got = os.path.getsize(tmp) if os.path.exists(tmp) else 0
    pos = s + got
    try:
        mode = "ab" if got else "wb"
        with open(tmp, mode) as f:
            while pos < e:
                req_end = min(pos + CHUNK - 1, e - 1)
                req = urllib.request.Request(
                    URL, headers={"User-Agent": "Mozilla/5.0",
                                  "Range": "bytes=%d-%d" % (pos, req_end)})
                try:
                    r = urllib.request.urlopen(req, timeout=90)
                    d = r.read()
                    r.close()
                except Exception:
                    time.sleep(2)
                    continue
                if not d:
                    time.sleep(2)
                    continue
                f.write(d)
                f.flush()
                got += len(d)
                pos += len(d)
                with lock:
                    done[0] += len(d)
        parts[i] = got
    except Exception as ex:
        parts[i] = -1
        print("线程%d失败 %s" % (i, ex), flush=True)


ts = [threading.Thread(target=worker, args=(i,), daemon=True) for i in range(NTHREAD)]
t0 = time.time()
for t in ts:
    t.start()

# 进度汇报（每 60 秒），主线程等待
while any(t.is_alive() for t in ts):
    time.sleep(60)
    dt = time.time() - t0
    print("进度 %.1fMB / %.1fMB  用时%.0fs  速度%.0fKB/s"
          % (done[0] / 1048576, remain / 1048576, dt, done[0] / 1024 / max(dt, 1)), flush=True)

for t in ts:
    t.join()

print("各段结果", parts, flush=True)
if any(x is None or x < 0 for x in parts):
    print("有失败段，请重跑本脚本续传", flush=True)
    raise SystemExit(1)

# 合并
with open(OUT, "r+b") as f:
    f.seek(have)
    for i in range(NTHREAD):
        tmp = "%s.part%d" % (OUT, i)
        with open(tmp, "rb") as pf:
            while True:
                b = pf.read(1024 * 256)
                if not b:
                    break
                f.write(b)
        os.remove(tmp)

final = os.path.getsize(OUT)
print("合并完成 %d / %d  %s" % (final, TOTAL, "OK" if final == TOTAL else "SIZE MISMATCH"),
      flush=True)
