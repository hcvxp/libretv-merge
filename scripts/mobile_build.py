#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 merged.json 全量转成手机端用的 mobile.json（存活源 + 全部成人站，由 build.py 决定，这里只做格式转换）。"""

import json
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

d = json.load(open(os.path.join(ROOT, "merged.json"), encoding="utf-8"))
sources = d.get("sources", [])
lives = d.get("liveSources", [])

payload = {
    "name": f"源清单 ({len(sources)} 点播 / {len(lives)} 直播) · {time.strftime('%Y-%m-%d %H:%M')}",
    "version": 2,
    "sources": sources,
    "liveSources": lives,
}

out = os.path.join(ROOT, "mobile.json")
json.dump(payload, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"写入 {out}：{len(sources)} 点播 / {len(lives)} 直播（已按存活筛过）")
