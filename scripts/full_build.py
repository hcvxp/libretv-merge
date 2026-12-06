#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 extras/keep-ab.json（A+B 精选）生成 merged.json / mobile.json / tvbox.json。

和 rebuild_from_paste.py 的分工：
  - rebuild_from_paste.py  -> healthy.json / healthy-tvbox.json（21 个干净源，每次实测）
  - full_build.py          -> merged.json / mobile.json / tvbox.json（A+B 共 64 个）

C 类（打不开的 73 个）已剔除；原始 137 存档仍在 extras/full-137.json，需要回滚时改 ARCHIVE 即可。
"""

import json
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ARCHIVE = os.path.join(ROOT, "extras", "keep-ab.json")


def main():
    d = json.load(open(ARCHIVE, encoding="utf-8"))
    srcs = d["sources"]
    lives = d.get("liveSources", [])

    # 非成人在前，成人站排最后（各自保持原有顺序：存活 -> 失效）
    srcs = [s for s in srcs if not s.get("isAdult")] + \
           [s for s in srcs if s.get("isAdult")]

    stamp = time.strftime("%Y-%m-%d %H:%M")
    n_adult = sum(1 for s in srcs if s.get("isAdult"))
    out = {
        "name": f"精选源 A+B ({len(srcs)} 点播 / {len(lives)} 直播) · {stamp}",
        "version": 2,
        "sources": srcs,
        "liveSources": lives,
    }
    for f in ("merged.json", "mobile.json"):
        json.dump(out, open(os.path.join(ROOT, f), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)

    sites = [{"key": f"v{i}", "name": s["name"], "type": 1, "api": s["url"],
              "searchable": 1, "quickSearch": 1, "filterable": 1, "ext": ""}
             for i, s in enumerate(srcs, 1)]
    cfg = {
        "name": f"精选影视接口 A+B · {len(sites)} 源 · {time.strftime('%Y-%m-%d')}",
        "spider": "",
        "wallpaper": "",
        "sites": sites,
        "lives": [{"name": l["name"], "url": l["url"], "group": "直播"}
                  for l in lives[:10]],
        "flags": ["youku", "qq", "iqiyi", "qiyi", "letv", "sohu", "tudou",
                  "pptv", "mgtv", "wasu", "bilibili"],
    }
    json.dump(cfg, open(os.path.join(ROOT, "tvbox.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    print(f"精选版已生成：{len(srcs)} 点播 / {len(lives)} 直播"
          f"（成人站 {n_adult} 个排末尾）")


if __name__ == "__main__":
    main()
