# -*- coding: utf-8 -*-
"""分段下载 sherpa-onnx 包：每次调用下载一段，追加到目标文件。
用法：sh py.sh chunk_dl.py <起始MB> <长度MB>
"""
import sys
import urllib.request

URL = ("https://ghproxy.net/https://github.com/k2-fsa/sherpa-onnx/releases/"
       "download/v2.0.1/sherpa-onnx-v2.0.1-android-armeabi-v7a-termux-shared.tar.bz2")
OUT = "/data/local/tmp/sherpa_v7.tar.bz2"
start = int(sys.argv[1]) * 1024 * 1024
length = int(sys.argv[2]) * 1024 * 1024
req = urllib.request.Request(URL, headers={"Range": "bytes=%d-%d" % (start, start + length - 1)})
with urllib.request.urlopen(req, timeout=120) as r:
    data = r.read()
    print("status", r.status, "got", len(data), "range", r.headers.get("Content-Range"))
with open(OUT, "r+b") as f:
    f.seek(start)
    f.write(data)
print("written at", start, "total now", __import__("os").path.getsize(OUT))
