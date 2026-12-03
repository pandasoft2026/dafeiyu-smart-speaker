# -*- coding: utf-8 -*-
import urllib.request,json
url=("https://api.open-meteo.com/v1/forecast?latitude=30.57&longitude=104.07"
     "&current=temperature_2m,weather_code&daily=weather_code,temperature_2m_max,temperature_2m_min"
     "&forecast_days=5&timezone=Asia%2FShanghai")
with urllib.request.urlopen(url,timeout=15) as r:
    d=json.load(r)
print("current:",d.get("current"))
print("daily keys:",list(d.get("daily",{}).keys()))
print("time:",d["daily"]["time"])
print("code:",d["daily"]["weather_code"])
print("max:",d["daily"]["temperature_2m_max"])
print("min:",d["daily"]["temperature_2m_min"])
