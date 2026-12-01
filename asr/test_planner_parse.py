# -*- coding: utf-8 -*-
"""G 组：语音建闹钟/备忘录/日程的解析层离线单测。

覆盖：cn_num / _parse_time / _parse_day / handle 全流程 / 解析失败兜底。
DB 重定向到临时文件，不碰设备真实数据。
"""
import os
import sys
import tempfile

# DB 重定向到临时文件（必须在 import planner 之前）
_tmp = tempfile.mktemp(suffix=".json")
os.environ["DFY_PLANNER_DB"] = _tmp

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import planner

planner.DB_PATH = _tmp

PASS = FAIL = 0


def check(name, got, want):
    global PASS, FAIL
    if got == want:
        PASS += 1
        print("OK  %s" % name)
    else:
        FAIL += 1
        print("XX  %s: got=%r want=%r" % (name, got, want))


# ---- G1: cn_num ----
check("cn_num 二十三", planner.cn_num("二十三"), 23)
check("cn_num 七", planner.cn_num("七"), 7)
check("cn_num 10", planner.cn_num("10"), 10)
check("cn_num 十二", planner.cn_num("十二"), 12)
check("cn_num 三十", planner.cn_num("三十"), 30)
check("cn_num 十五", planner.cn_num("十五"), 15)
check("cn_num 空串", planner.cn_num(""), None)
check("cn_num 乱串", planner.cn_num("abc"), None)

# ---- G2: _parse_time ----
check("parse 7点半", planner._parse_time("7点半"), (7, 30))
check("parse 14:30", planner._parse_time("14:30"), (14, 30))
check("parse 下午三点", planner._parse_time("下午三点"), (15, 0))
check("parse 晚上十点半", planner._parse_time("晚上十点半"), (22, 30))
check("parse 十五分", planner._parse_time("三点十五分"), (3, 15))
check("parse 09:05", planner._parse_time("09:05"), (9, 5))
check("parse 中午十二点", planner._parse_time("中午十二点"), (12, 0))
check("parse 无效", planner._parse_time("随便说说"), None)
check("parse 25点", planner._parse_time("25点"), None)

# ---- G3: _parse_day ----
check("parse 今天", planner._parse_day("今天"), 0)
check("parse 明天", planner._parse_day("明天"), 1)
check("parse 后天", planner._parse_day("后天"), 2)
check("parse 大后天", planner._parse_day("大后天"), 3)
import datetime
today = datetime.date.today()
w = "一二三四五六日"[today.weekday()]
check("parse 本周X(今天)", planner._parse_day("周%s" % w), 0)
# 下周一：距今天 1~7 天（修复前算成 13）
d = planner._parse_day("下周一")
check("parse 下周一 1<=d<=7", 1 <= d <= 7, True)
check("parse 11月27号", planner._parse_day("11月27号"), (datetime.date(today.year, 11, 27) - today).days)
check("parse 无效", planner._parse_day("随便"), None)

# ---- G4: handle 全流程（落库验证）----
planner._load.__globals__["DB_PATH"] = _tmp
r = planner.handle("明天下午三点提醒我喝水")
check("handle 闹钟类型", r["type"], "say")
check("handle 闹钟内容", r["answer"], "好嘞，明天 15:00 的「我喝水」闹钟设好啦～")
d = planner._load()
check("handle 落库 h", d["alarms"][-1]["h"], 15)
check("handle 落库 m", d["alarms"][-1]["m"], 0)
check("handle 落库 day", d["alarms"][-1]["day"], 1)

r = planner.handle("记一下明早八点开会别迟到")
check("handle 备忘录", "记好啦" in r["answer"], True)
d = planner._load()
check("handle 备忘录落库", d["notes"][-1]["text"], "明早八点开会别迟到")

r = planner.handle("下周一下午两点安排团队周会")
check("handle 日程", "日程" in r["answer"] or r["type"] == "say", True)
d = planner._load()
check("handle 日程落库", d["events"][-1]["text"], "团队周会")

r = planner.handle("打开闹钟")
check("handle 打开闹钟", r["type"], "card")
check("handle 打开闹钟带卡片", "card" in r, True)

# ---- G5: 解析失败兜底 ----
r = planner.handle("帮我记一下")
check("handle 无内容提示", "要记什么" in r["answer"], True)
r = planner.handle("今天天气怎么样")
check("handle 非指令返回 None", r, None)
r = planner.handle("")
check("handle 空文本 None", r, None)
r = planner.handle("十点叫我")
check("handle 十点叫我（无语义词）", r, None)

print("\n%d 通过 / %d 失败" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
