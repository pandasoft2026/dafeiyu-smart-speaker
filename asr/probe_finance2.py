# -*- coding: utf-8 -*-
import urllib.request
UA={"User-Agent":"Mozilla/5.0","Referer":"https://finance.sina.com.cn"}
def get(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers=UA),timeout=12) as r:
            return r.read().decode("gbk","replace")
    except Exception as e:
        return "ERR "+str(e)[:60]

print("=== 腾讯：美股/港股/日韩/黄金 ===")
print(get("https://qt.gtimg.cn/q=usDJI,usIXIC,usINX,hkHSI,hkHSTECH,jpNI225,krKS11,hf_XAU,hf_GC")[:2500])
print("\n=== 新浪：全球指数 ===")
print(get("https://hq.sinajs.cn/list=gb_dji,gb_ixic,gb_inx,int_nikkei,int_hangseng,int_kospi,hf_XAU,hf_GC")[:2500])
