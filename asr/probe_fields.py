# -*- coding: utf-8 -*-
import urllib.request
UA={"User-Agent":"Mozilla/5.0","Referer":"https://finance.sina.com.cn"}
with urllib.request.urlopen(urllib.request.Request("https://qt.gtimg.cn/q=usDJI,sh000001,hkHSI",headers=UA),timeout=10) as r:
    txt=r.read().decode("gbk","replace")
for line in txt.strip().split(";"):
    if "=" not in line: continue
    key=line.split("=")[0].strip(); val=line.split('"')[1]
    f=val.split("~")
    print("###",key,"共",len(f),"字段")
    for i in (1,3,4,5,30,31,32,33):
        if i<len(f): print("  [%d]=%r"%(i,f[i]))
