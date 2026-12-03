# -*- coding: utf-8 -*-
import ctypes
p="/data/local/tmp/sherpa_static/jniLibs/armeabi-v7a/libsherpa-onnx-jni.so"
try:
    lib=ctypes.CDLL(p)
    print("LOAD OK",lib)
except Exception as e:
    print("LOAD FAIL",e)
