# -*- coding: utf-8 -*-
"""用 ctypes 直接加载 sherpa-onnx C API，绕开命令行二进制的 libc++ 依赖问题"""
import ctypes, os, sys, wave, array

LIBDIR = "/data/local/tmp/sherpa/sherpa-onnx-v2.0.3-android-armeabi-v7a-termux-shared/lib"
MODEL = "/data/local/tmp/sherpa/models/sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01"

# 预加载 AAR 的库（自带静态 libc++ 的部分）
lib = ctypes.CDLL(os.path.join(LIBDIR, "libsherpa-onnx-c-api.so"))
print("C API 加载成功")

# 定义配置结构（sherpa-onnx OnlineRecognizerConfig 简化版）
# 用字符串方式构造配置太复杂，改用官方的 sherpa-onnx Python 包装思路：
# 通过 OnlineRecognizerConfig 的 C 函数创建
lib.CreateOnlineRecognizerConfig.restype = ctypes.c_void_p

cfg = lib.CreateOnlineRecognizerConfig()
print("config", cfg)

# 这个方向需要完整结构体定义，太繁琐。先验证库能否加载即可。
