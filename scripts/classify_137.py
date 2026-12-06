#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把全量 137 源分三类：
   A 可用     接口能返回片单，且能搜到片（能搜到 = 真能用）
   B 半死     接口活着（返回热门列表），但搜片搜不到
   C 打不开   接口超时 / 域名失效 / 返回非 JSON
"""

import json
import os
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"}
KEYWORDS = ("流浪地球", "哪吒")
ADULT_KW = ("黄", "黑料", "番号", "🔞", "麻豆", "杏吧", "老色", "豆豆", "传媒",
            "白嫖", "美少女", "水机", "香x", "夜色", "羞羞", "蜜桃", "果冻",
            "天美", "星空", "伦理", "福利", "无码", "里番", "情色", "色情")


def get(url, timeout=8):
    req = urllib.request.Request(url, headers=UA)
    return urllib.request.urlopen(req, timeout=timeout).read()


def query(api, params):
    sep = "&" if "?" in api else "?"
    url = f"{api}{sep}{params}"
    try:
        js = json.loads(get(url, 8))
        return js.get("list") or []
    except Exception:
        return None


def check(src):
    name = src["name"]
    api = src["url"]
    adult = bool(src.get("isAdult")) or any(k in name.lower() for k in ADULT_KW)

    lst = query(api, "ac=videolist&pg=1")
    if lst is None:
        lst = query(api, "ac=detail&pg=1")   # 换参数再试一次
    if lst is None:
        return {"name": name, "url": api, "cls": "C", "adult": adult,
                "hits": 0, "note": "接口无响应"}

    for kw in KEYWORDS:
        hits = query(api, f"ac=videolist&wd={urllib.parse.quote(kw)}")
        if hits is None:
            hits = query(api, f"ac=detail&wd={urllib.parse.quote(kw)}")
        if hits:
            return {"name": name, "url": api, "cls": "A", "adult": adult,
                    "hits": len(hits), "note": f"搜到「{kw}」{len(hits)} 部"}

    return {"name": name, "url": api, "cls": "B", "adult": adult,
            "hits": 0, "note": f"接口活（{len(lst)} 条列表）但搜不到片"}


def main():
    data = json.load(open(os.path.join(ROOT, "extras", "full-137.json"), encoding="utf-8"))
    srcs = data["sources"]
    print(f"待检 {len(srcs)} 个源，开始…", flush=True)
    t0 = time.time()
    with ThreadPoolExecutor(20) as ex:
        rows = list(ex.map(check, srcs))
    print(f"完成，用时 {time.time() - t0:.0f}s", flush=True)

    order = {"A": 0, "B": 1, "C": 2}
    rows.sort(key=lambda r: (order[r["cls"]], r["adult"], -r["hits"]))

    json.dump(rows, open(os.path.join(ROOT, "classify-137.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    groups = {"A": [], "B": [], "C": []}
    for r in rows:
        groups[r["cls"]].append(r)

    lines = ["# 137 个源体检分类", "",
             f"检查时间：{time.strftime('%Y-%m-%d %H:%M')}", "",
             "| 类别 | 含义 | 数量 |", "|---|---|---|",
             f"| A 可用 | 接口通 + 能搜到片 | {len(groups['A'])} |",
             f"| B 半死 | 接口活，但搜不到片 | {len(groups['B'])} |",
             f"| C 打不开 | 超时 / 域名失效 | {len(groups['C'])} |",
             f"| 合计 | | {len(rows)} |", ""]

    titles = {"A": "A 类 · 可用（接口通 + 能搜到片）",
              "B": "B 类 · 半死（接口活，搜不到片）",
              "C": "C 类 · 打不开（超时 / 失效）"}
    for cls in ("A", "B", "C"):
        lines.append(f"## {titles[cls]}（{len(groups[cls])} 个）")
        lines.append("")
        if not groups[cls]:
            lines += ["（无）", ""]
            continue
        lines += ["| # | 名称 | 成人 | 说明 | 接口 |", "|---|---|---|---|---|"]
        for i, r in enumerate(groups[cls], 1):
            lines.append(f"| {i} | {r['name']} | {'是' if r['adult'] else ''} | "
                         f"{r['note']} | `{r['url']}` |")
        lines.append("")

    md = os.path.join(os.path.dirname(ROOT), "137源体检分类.md")
    open(md, "w", encoding="utf-8").write("\n".join(lines))

    print(f"\nA 可用 {len(groups['A'])} | B 半死 {len(groups['B'])} | C 打不开 {len(groups['C'])}")
    print("A 类名单：" + "、".join(r["name"] for r in groups["A"]))
    print(f"\n报告：{md}")


if __name__ == "__main__":
    main()
