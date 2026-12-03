# -*- coding: utf-8 -*-
import urllib.request
UA={"User-Agent":"Mozilla/5.0","Referer":"https://finance.sina.com.cn"}
def g(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers=UA),timeout=10) as r:
            return r.read().decode("gbk","replace")
    except Exception as e: return "ERR"+str(e)[:40]
print("上海金:", g("https://hq.sinajs.cn/list=gds_AUTD,gds_AU9999,gds_AU100G")[:700])
print("---汇率---:", g("https://hq.sinajs.cn/list=fx_susdcny")[:300])
print("---韩国/日经备选---:", g("https://qt.gtimg.cn/q=usDJI,int_nikkei,int_kospi,krKOSPI200,.KS11")[:500])
