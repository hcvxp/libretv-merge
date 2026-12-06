#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""逐个源抓分类 + 首页片名，判断是不是成人站（不靠名字猜）"""
import json, urllib.request, urllib.parse, concurrent.futures, re, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = {"User-Agent": "Mozilla/5.0"}

ADULT_WORDS = ["伦理","三级","福利","自拍","写真","无码","有码","成人","情色","艳情",
               "偷拍","激情","性爱","做爱","约炮","探花","里番","麻豆","传媒","女主播",
               "av","无码","人妻","熟女","萝莉","巨乳","丝袜","口交","抽插","高潮"]

def get(url, t=8):
    r = urllib.request.Request(url, headers=UA)
    return urllib.request.urlopen(r, timeout=t).read().decode("utf-8", "ignore")

def judge(src):
    api = src["url"]
    sep = "&" if "?" in api else "?"
    cls_txt, names = "", []
    try:
        js = json.loads(get(f"{api}{sep}ac=list", 8))
        for c in (js.get("class") or []):
            cls_txt += str(c.get("type_name", "")) + " "
    except Exception:
        pass
    try:
        js = json.loads(get(f"{api}{sep}ac=videolist&pg=1", 8))
        for v in (js.get("list") or [])[:25]:
            names.append(str(v.get("vod_name", "")))
            cls_txt += str(v.get("vod_class", "")) + " "
    except Exception:
        pass

    blob = (cls_txt + " " + " ".join(names)).lower()
    hits = [w for w in ADULT_WORDS if w.lower() in blob]
    # 分类 / 片名里出现成人词
    score = len(set(hits))
    return {"name": src["name"], "url": api, "score": score,
            "hits": sorted(set(hits))[:8],
            "sample": " / ".join(names[:3]), "classes": cls_txt.strip()[:80]}

d = json.load(open(os.path.join(ROOT, "healthy.json"), encoding="utf-8"))
srcs = d["sources"]
rows = []
with concurrent.futures.ThreadPoolExecutor(16) as ex:
    for r in ex.map(judge, srcs):
        rows.append(r)

rows.sort(key=lambda r: -r["score"])
for r in rows:
    flag = "★成人" if r["score"] >= 3 else ("?可疑" if r["score"] >= 1 else "  正常")
    print(f'{flag} score={r["score"]:<2} {r["name"]:<14} | {",".join(r["hits"])[:40]:<40} | {r["sample"][:50]}')

json.dump(rows, open(os.path.join(ROOT, "_audit.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("\n共", len(rows), "个源；疑似成人", sum(1 for r in rows if r["score"] >= 3))
