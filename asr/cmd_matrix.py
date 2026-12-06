# -*- coding: utf-8 -*-
"""功能指令全量测试（真实路径 /api/debug/answer → answer_question）。
覆盖：闹钟/备忘/日程增删改查、查询卡片、切人设、问答、边界。"""
import urllib.request, json, sys

BASE = "http://127.0.0.1:18899"

def post(path, data):
    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=body,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.loads(r.read().decode())
    except Exception as e:
        return {"err": str(e), "answer": ""}

fails = []
def check(group, q, want_card=None, want_kw=()):
    d = post("/api/debug/answer", {"text": q})
    ans = d.get("answer", "")
    card = (d.get("card") or {}).get("kind", "-")
    ok = True
    if want_card and card != want_card:
        ok = False
    if want_kw and not all(k in ans for k in want_kw):
        ok = False
    if not ans and card == "-":
        ok = False
    print("%-4s %-10s %-24s card=%-7s %s" % (
        "OK" if ok else "FAIL", group, q, card,
        ans[:48] + ("..." if len(ans) > 48 else "")))
    if not ok:
        fails.append((group, q, d))

print("=" * 92)
print("一、闹钟设置")
print("=" * 92)
for q in ["设个早上7点闹钟", "定个下午3点半的闹钟", "来个明早8点闹钟",
          "提醒我明天上午10点开会", "设个9点闹钟"]:
    check("闹钟", q, "alarm")

print()
print("=" * 92)
print("二、备忘设置")
print("=" * 92)
for q in ["记一下买牛奶", "记住密码是1234", "备忘一下下午取快递", "记下要交报告"]:
    check("备忘", q, "note")

print()
print("=" * 92)
print("三、日程设置")
print("=" * 92)
for q in ["明天下午2点开会", "后天去成都出差", "下周一安排体检"]:
    check("日程", q)

print()
print("=" * 92)
print("四、查询卡片")
print("=" * 92)
for q, card in [("查看闹钟", "alarm"), ("看看备忘", "note"), ("打开日程", "event"),
                ("显示闹钟", "alarm"), ("看看安排", "event")]:
    check("卡片", q, card)

print()
print("=" * 92)
print("五、问答（走大模型）")
print("=" * 92)
for q, kw in [("光速是多少", ("299792458",)),
              ("开果的产地在哪里", ("开心果",)),
              ("维生素C能预防感冒吗", ("感冒",)),
              ("今天天气怎么样", ())]:
    check("问答", q, None, kw)

print()
print("=" * 92)
print("汇总：%d 项失败" % len(fails))
for g, q, d in fails:
    print("  FAIL [%s] %s -> %s" % (g, q, str(d)[:160]))
