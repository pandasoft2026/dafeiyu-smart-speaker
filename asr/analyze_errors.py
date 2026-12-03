# -*- coding: utf-8 -*-
"""从日志挖出所有 turn 识别结果，统计错误模式。"""
import re,collections
p="/data/local/tmp/voicebot/svc.log"
L=open(p,encoding="utf-8",errors="replace").read().splitlines()
turns=[]
for x in L:
    m=re.search(r'turn peak=\d+ conf=[\d.]+ -> \'(.*?)\' \(([\d.]+)s\)',x)
    if m:
        turns.append((m.group(1),float(m.group(2))))
# heard 事件（真正发给大模型的）
heards=[]
for x in L:
    m=re.search(r"event \{'type': 'heard', 'q': '(.*?)', 'streaming'",x)
    if m: heards.append(m.group(1))
print("总turn",len(turns),"总heard",len(heards))
print("\n=== 最近60条识别结果 ===")
for t,d in turns[-60:]: print("  %.2fs %r"%(d,t))
print("\n=== 长度分布 ===")
c=collections.Counter(len(t) for t,d in turns)
print(sorted(c.items()))
# 短句（<=2字）占比——这些是截断/误识别
short=[t for t,d in turns if len(t)<=2]
print("\n=== 短句(<=2字) %d 条 ==="%len(short))
print(collections.Counter(short).most_common(20))
