#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""基于 extras/paste-49.json：
1) 剔除成人站  2) 接口测活（8s，失败复测 15s）
3) 深查：能否搜到片 + 首个播放地址是否可拉流
4) 只输出「搜得到片」的源（能拉流的排前面），生成 5 份清单。
"""

import json
import os
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"}

ADULT_KW = ["伦理", "福利", "无码", "有码", "里番", "黑料", "番号", "麻豆", "传媒",
            "swag", "91", "自拍", "偷拍", "擦边", "情色", "色情", "成人", "三级",
            "网红", "主播", "门事件", "cosplay", "黑丝", "黄色", "🔞", "夜色",
            "羞羞", "蜜桃", "果冻", "天美", "星空传媒", "杏吧", "老色", "搜av",
            "黄av", "白嫖", "美少女", "x水机", "香x儿", "新极品", "豆豆"]

TEST_WORDS = ["流浪地球", "哪吒"]


def is_adult(s):
    if s.get("isAdult"):
        return True
    low = (s.get("name") or "").lower()
    return any(k.lower() in low for k in ADULT_KW)


def http_get(url, timeout, referer=None):
    h = dict(UA)
    if referer:
        h["Referer"] = referer
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def safe(url):
    return urllib.parse.quote(url, safe=":/?&=%@+#,;~!*()'")


def probe(api, timeout=8):
    """接口是否返回非空列表"""
    sep = "&" if "?" in api else "?"
    for ac in ("videolist", "detail"):
        try:
            data = json.loads(http_get(f"{api}{sep}ac={ac}&pg=1", timeout))
            if data.get("list"):
                return True
        except Exception:
            continue
    return False


def search(api, kw):
    sep = "&" if "?" in api else "?"
    for ac in ("videolist", "detail"):
        try:
            data = json.loads(http_get(f"{api}{sep}ac={ac}&wd={urllib.parse.quote(kw)}", 7))
            lst = data.get("list") or []
            if lst:
                return lst
        except Exception:
            continue
    return []


def playable(url, referer):
    try:
        body = http_get(safe(url), 9, referer)
    except Exception:
        try:
            body = http_get(safe(url), 9)
        except Exception as e:
            return False, type(e).__name__
    if b"#EXTM3U" in body[:300]:
        lines = [l for l in body.decode("utf-8", "ignore").splitlines()
                 if l and not l.startswith("#")]
        if not lines:
            return False, "空列表"
        seg = lines[-1]
        if not seg.startswith("http"):
            seg = url.rsplit("/", 1)[0] + "/" + seg
        try:
            r = urllib.request.urlopen(
                urllib.request.Request(safe(seg), headers=UA), timeout=9)
            n = len(r.read(65536))
            return n > 1000, f"{n}B"
        except Exception as e:
            return False, "分片" + type(e).__name__
    return len(body) > 1000, f"{len(body)}B"


def deep(src):
    """返回 (命中数, 是否可播, 备注)"""
    host = "https://" + urllib.parse.urlparse(src["url"]).hostname + "/"
    for kw in TEST_WORDS:
        lst = search(src["url"], kw)
        if not lst:
            continue
        pu = lst[0].get("vod_play_url") or ""
        parts = [p for p in pu.split("#") if "$" in p]
        if not parts:
            return len(lst), False, "无播放地址"
        u = parts[0].split("$", 1)[1]
        ok, note = playable(u, host)
        return len(lst), ok, note
    return 0, False, "搜不到"


def main():
    raw = json.load(open(os.path.join(ROOT, "extras", "paste-49.json"), encoding="utf-8"))
    all_src = raw.get("sources", [])
    print(f"原始 {len(all_src)} 个源")

    seen, clean, adults = set(), [], []
    for s in all_src:
        if is_adult(s):
            adults.append(s["name"])
            continue
        k = s["url"].rstrip("/").lower()
        if k in seen:
            continue
        seen.add(k)
        clean.append(s)
    print(f"剔除成人 {len(adults)} 个：{'、'.join(adults) or '无'}")
    print(f"待测 {len(clean)} 个")

    # 第二轮接口测活
    with ThreadPoolExecutor(12) as ex:
        ok1 = list(ex.map(lambda s: probe(s["url"], 8), clean))
    slow = [s for s, ok in zip(clean, ok1) if not ok]
    alive = [s for s, ok in zip(clean, ok1) if ok]
    if slow:
        print(f"复测 {len(slow)} 个慢源（15s）...")
        with ThreadPoolExecutor(12) as ex:
            ok2 = list(ex.map(lambda s: probe(s["url"], 15), slow))
        alive += [s for s, ok in zip(slow, ok2) if ok]
    print(f"接口存活 {len(alive)}/{len(clean)}")

    # 深查
    with ThreadPoolExecutor(10) as ex:
        deep_res = list(ex.map(deep, alive))

    keep, drop = [], []
    for s, (hit, play, note) in zip(alive, deep_res):
        if hit > 0:
            keep.append((s, hit, play, note))
        else:
            drop.append(s["name"])

    keep.sort(key=lambda x: (not x[2], -x[1]))
    print(f"\n可用 {len(keep)} 个（能搜到片）：")
    for s, hit, play, note in keep:
        print(f"  {'可播' if play else '待验'}  {hit:>2} 命中  {note:14} {s['name']}")
    print(f"\n剔除 {len(drop)} 个（接口活但搜不到片）：{'、'.join(drop) or '无'}")

    out_src = []
    for s, hit, play, note in keep:
        e = {"name": s["name"], "url": s["url"]}
        if s.get("detail"):
            e["detail"] = s["detail"]
        out_src.append(e)

    stamp = time.strftime("%Y-%m-%d %H:%M")
    merged = {"name": f"健康源 ({len(out_src)} 点播 / 0 直播) · {stamp}",
              "version": 2, "sources": out_src, "liveSources": []}
    # 只写「干净版」；merged/mobile/tvbox 由 full_build.py 从 137 全量存档生成，别覆盖
    for f in ("healthy.json",):
        json.dump(merged, open(os.path.join(ROOT, f), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)

    sites = [{"key": f"h{i}", "name": s["name"], "type": 1, "api": s["url"],
              "searchable": 1, "quickSearch": 1, "filterable": 1, "ext": ""}
             for i, s in enumerate(out_src, 1)]
    cfg = {"name": f"健康影视接口 · {len(sites)} 源 · {time.strftime('%Y-%m-%d')}",
           "spider": "", "wallpaper": "", "sites": sites, "lives": [],
           "flags": ["youku", "qq", "iqiyi", "qiyi", "letv", "sohu", "tudou",
                     "pptv", "mgtv", "wasu", "bilibili"]}
    # 只写「干净版」TVBox；tvbox.json 由 full_build.py 生成
    for f in ("healthy-tvbox.json",):
        json.dump(cfg, open(os.path.join(ROOT, f), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)

    print(f"\n已写入 healthy.json / healthy-tvbox.json（{len(out_src)} 源，干净版）")


if __name__ == "__main__":
    main()
