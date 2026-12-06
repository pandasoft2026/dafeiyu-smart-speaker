# -*- coding: utf-8 -*-
"""端到端测试矩阵：唤醒分流 + 问答 + 配置健康。
通过 HTTP 接口测试，不依赖物理音频（PC 喇叭回环在本环境不通）。"""
import urllib.request, json, time

BASE = "http://127.0.0.1:18899"

def post(path, data):
    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=body,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.loads(r.read().decode())
    except Exception as e:
        return {"err": str(e)}

def get(path):
    try:
        with urllib.request.urlopen(BASE + path, timeout=30) as r:
            return json.loads(r.read().decode())
    except Exception as e:
        return {"err": str(e)}

fails = []
def check(name, got, cond, detail=""):
    ok = cond(got)
    print("%-4s %-34s %s" % ("OK" if ok else "FAIL", name, detail or str(got)[:90]))
    if not ok:
        fails.append((name, got))

print("=" * 76)
print("一、唤醒分流 (/api/route)")
print("=" * 76)
wake_cases = [
    ("肥鱼肥鱼", True, "标准唤醒"),
    ("所肥鱼", True, "前导杂字"),
    ("飞飞", True, "双首字吞音"),
    ("肥鱼肥鱼今天天气怎么样", True, "唤醒+问题"),
    ("所以所", False, "完全识别错"),
    ("今天天气怎么样", False, "无唤醒词"),
    ("我想吃红烧肥鱼这道菜", False, "长句提到名字"),
    ("", False, "空文本"),
]
for text, want, note in wake_cases:
    d = post("/api/route", {"text": text})
    got = bool(d.get("wake"))
    check(note, d, lambda x, w=want: bool(x.get("wake")) == w,
          "%-16r wake=%s q=%r" % (text, got, d.get("q", "")))

print()
print("=" * 76)
print("二、问答质量 (/api/ask)")
print("=" * 76)
q_cases = [
    ("光速是多少", "299792458"),
    ("维生素C能预防感冒吗", "感冒"),
    ("开果的产地在哪里", "开心果"),
    ("为什么屏幕会自动熄灭", ""),
    ("今天天气怎样", ""),
]
for q, keyword in q_cases:
    d = post("/api/ask", {"text": q})
    ans = d.get("answer", "")
    got_ok = bool(ans) and (keyword == "" or keyword in ans)
    check(q, d, lambda x, k=keyword: bool(x.get("answer")) and (k == "" or k in x.get("answer", "")),
          ans[:100] if ans else "空回答")

print()
print("=" * 76)
print("三、服务健康与配置")
print("=" * 76)
h = get("/health")
check("health", h, lambda x: x.get("ok") and x.get("asr") and x.get("tts"), str(h)[:100])
cfg = get("/api/config")
rt = cfg.get("_runtime", {})
check("配置运行时", cfg, lambda x: x.get("_runtime", {}).get("wake") is True,
      "gate=%s idle=%s wake=%s" % (rt.get("gate"), rt.get("idle_off"), rt.get("wake")))
peak = get("/api/peak")
check("实时峰值接口", peak, lambda x: "peak" in x, str(peak))

print()
print("=" * 76)
print("汇总：%d 项失败" % len(fails))
for n, g in fails:
    print("  FAIL %s -> %s" % (n, str(g)[:120]))
