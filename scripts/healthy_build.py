#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 merged.json 生成「纯净版」清单：剔除所有成人站，输出
  healthy.json       —— LibreTV 订阅用
  healthy-tvbox.json —— TVBox / 影视仓 接口用
"""

import json
import os
import re
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# 兜底关键词（build.py 漏标时这里再挡一次）
ADULT_WORDS = [
    "黄色", "黄av", "黑料", "番号", "🔞", "麻豆", "美少女", "白嫖", "香x儿",
    "x水机", "新极品", "豆豆", "搜av", "杏吧", "老色", "色欲", "偷拍",
]


def is_adult(src):
    if src.get("isAdult"):
        return True
    name = (src.get("name") or "").lower()
    return any(w.lower() in name for w in ADULT_WORDS)


def main():
    d = json.load(open(os.path.join(ROOT, "merged.json"), encoding="utf-8"))
    all_src = d.get("sources", [])
    clean = [s for s in all_src if not is_adult(s)]
    removed = len(all_src) - len(clean)
    lives = d.get("liveSources", [])

    # 1) LibreTV 订阅
    payload = {
        "name": f"纯净版源清单 ({len(clean)} 点播 / {len(lives)} 直播) · {time.strftime('%Y-%m-%d %H:%M')}",
        "version": 2,
        "sources": clean,
        "liveSources": lives,
    }
    out1 = os.path.join(ROOT, "healthy.json")
    json.dump(payload, open(out1, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # 2) TVBox / 影视仓 接口
    sites = [{
        "key": f"h{i}",
        "name": s["name"],
        "type": 1,
        "api": s["url"],
        "searchable": 1,
        "quickSearch": 1,
        "filterable": 1,
        "ext": "",
    } for i, s in enumerate(clean, 1)]

    cfg = {
        "name": f"纯净影视接口 · {len(sites)} 源 · {time.strftime('%Y-%m-%d')}",
        "spider": "",
        "wallpaper": "",
        "sites": sites,
        "lives": [{"name": l["name"], "url": l["url"], "group": "直播"} for l in lives[:10]],
        "flags": ["youku", "qq", "iqiyi", "qiyi", "letv", "sohu", "tudou",
                  "pptv", "mgtv", "wasu", "bilibili"],
    }
    out2 = os.path.join(ROOT, "healthy-tvbox.json")
    json.dump(cfg, open(out2, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print(f"剔除成人源 {removed} 个")
    print(f"写入 {out1}：{len(clean)} 点播 / {len(lives)} 直播")
    print(f"写入 {out2}：{len(sites)} 站点 / {len(cfg['lives'])} 直播")


if __name__ == "__main__":
    main()
