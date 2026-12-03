# -*- coding: utf-8 -*-
"""验证 Edge TTS 的 WebSocket 能否一条连接合成多句（省掉每次握手）。

在一句 turn.end 之后，直接再发 speech.config + ssml，看是否还能收到音频。
"""
import time
import edge_tts_lite as E

sock = E._connect(timeout=8)


def synth_on(sock, text, n):
    t0 = time.time()
    cfg = ("X-Timestamp:%s\r\n"
           "Content-Type:application/json; charset=utf-8\r\n"
           "Path:speech.config\r\n\r\n"
           '{"context":{"synthesis":{"audio":{"metadataoptions":'
           '{"sentenceBoundaryEnabled":"false","wordBoundaryEnabled":"false"},'
           '"outputFormat":"%s"}}}}\r\n' % (E._js_date(), E.OUTPUT_FORMAT))
    E._send_text(sock, cfg)
    ssml = ("X-RequestId:%s\r\n"
            "Content-Type:application/ssml+xml\r\n"
            "X-Timestamp:%sZ\r\n"
            "Path:ssml\r\n\r\n"
            "%s" % (__import__('uuid').uuid4().hex, E._js_date(),
                    E._ssml(text, "zh-CN-XiaoyiNeural", 28, 4)))
    E._send_text(sock, ssml)

    import struct
    audio = []
    while True:
        op, data, fin = E._read_frame(sock)
        if op == 0x8:
            break
        if op == 0x1:
            if "Path:turn.end" in data.decode("utf-8", "replace"):
                break
            continue
        if op == 0x2 and len(data) >= 2:
            hlen = struct.unpack(">H", data[:2])[0]
            if "Path:audio" in data[2:2 + hlen].decode("latin-1", "replace"):
                audio.append(data[2 + hlen:])
    out = b"".join(audio)
    print("第%d句: %.2fs, %d 字节" % (n, time.time() - t0, len(out)))
    return out


try:
    a = synth_on(sock, "第一句话，测试连接复用。", 1)
    b = synth_on(sock, "第二句话，看看还能不能出声。", 2)
    c = synth_on(sock, "第三句话。", 3)
    print("结果:", "复用成功" if (a and b and c) else "复用失败")
except Exception as e:
    print("复用失败:", type(e).__name__, e)
finally:
    try:
        sock.close()
    except Exception:
        pass
