#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 merged.json 全量转成手机端用的 mobile.json（不做存活/测速过滤，一个都不删）。"""

import json
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

d = json.load(open(os.path.join(ROOT, "merged.json"), encoding="utf-8"))
sources = d.get("sources", [])
lives = d.get("liveSources", [])

payload = {
    "name": f"全量源 ({len(sources)} 点播 / {len(lives)} 直播) · {time.strftime('%Y-%m-%d %H:%M')}",
    "version": 2,
    "sources": sources,
    "liveSources": lives,
}

out = os.path.join(ROOT, "mobile.json")
json.dump(payload, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"写入 {out}：{len(sources)} 点播 / {len(lives)} 直播（全量，未过滤）")
