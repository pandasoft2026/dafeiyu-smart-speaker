# -*- coding: utf-8 -*-
import urllib.request
UA={"User-Agent":"Mozilla/5.0","Referer":"https://finance.sina.com.cn"}
def g(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers=UA),timeout=10) as r:
            return r.read().decode("gbk","replace")
    except Exception as e: return "ERR"+str(e)[:40]
print("新浪全球int:", g("https://hq.sinajs.cn/list=int_nikkei,int_hangseng,int_kospi,int_kospi200,int_dji,int_nasdaq,int_sp500")[:900])
print("---腾讯日经---")
print(g("https://qt.gtimg.cn/q=jpNI225,krKOSPI,int_nikkei,int_kospi,s_sh000001")[:900])
print("---人民币金价---")
print(g("https://qt.gtimg.cn/q=hf_XAU,hf_GC,sh518880")[:600])
