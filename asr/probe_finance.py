# -*- coding: utf-8 -*-
"""探测设备端能否访问各类公开行情/天气接口"""
import urllib.request, time
UA = {"User-Agent": "Mozilla/5.0", "Referer": "https://finance.sina.com.cn"}
tests = [
    ("新浪A股/指数", "https://hq.sinajs.cn/list=sh000001,sz399001,hkHSI"),
    ("腾讯行情", "https://qt.gtimg.cn/q=sh000001,usDJI,hkHSI"),
    ("东财指数", "https://push2.eastmoney.com/api/qt/ulist.np/get?secids=1.000001,0.399001,100.DJIA&fields=f2,f3,f4,f12,f14"),
    ("新浪黄金", "https://hq.sinajs.cn/list=hf_XAU,hf_GC"),
    ("Open-Meteo", "https://api.open-meteo.com/v1/forecast?latitude=31.47&longitude=104.74&current=temperature_2m,weather_code"),
]
for name, url in tests:
    t0 = time.time()
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=12) as r:
            data = r.read(400)
        print("OK  %-14s %.2fs  %r" % (name, time.time()-t0, data[:120]))
    except Exception as e:
        print("FAIL %-14s %.2fs  %s %s" % (name, time.time()-t0, type(e).__name__, str(e)[:50]))
