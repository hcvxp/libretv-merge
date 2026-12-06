#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 mobile.json 转成 TVBox / 影视仓 能吃的接口文件 tvbox.json。"""

import json
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

d = json.load(open(os.path.join(ROOT, "mobile.json"), encoding="utf-8"))

sites = []
for i, s in enumerate(d.get("sources", []), 1):
    sites.append({
        "key": f"v{i}",
        "name": s["name"],
        "type": 1,                    # 1 = 苹果CMS 采集接口，不需要 spider
        "api": s["url"],
        "searchable": 1,
        "quickSearch": 1,
        "filterable": 1,
        "ext": "",
    })

lives = [{"name": l["name"], "url": l["url"], "group": "直播"}
         for l in d.get("liveSources", [])[:10]]

cfg = {
    "name": f"手机精选接口 · {len(sites)} 源 · {time.strftime('%Y-%m-%d')}",
    "spider": "",
    "wallpaper": "",
    "sites": sites,
    "lives": lives,
    "flags": ["youku", "qq", "iqiyi", "qiyi", "letv", "sohu", "tudou",
              "pptv", "mgtv", "wasu", "bilibili"],
}

out = os.path.join(ROOT, "tvbox.json")
json.dump(cfg, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"写入 {out}：{len(sites)} 站点 / {len(lives)} 直播")
