#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LibreTV 订阅源合并 + 测活

流程：拉取多个上游订阅 -> 按 URL 去重 -> 并发实测每个点播源 -> 只保留存活的
      -> 输出一份 LibreTV-SourceList 格式的 merged.json

只用标准库，GitHub Actions 里无需 pip install。
"""

import json
import os
import ssl
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta

# ---------------- 配置 ----------------

# 上游订阅地址。优先用镜像（国内/海外都稳），失败时自动回退到原始地址。
UPSTREAM = [
    ("手动补充 49 源", ["extras/manual-49.json"]),  # 仓库内本地文件，不走网络
    ("e915779 自动更新", [
        "https://cdn.jsdelivr.net/gh/e915779-rgb/libretv-sources@main/sources.json",
        "https://raw.githubusercontent.com/e915779-rgb/libretv-sources/main/sources.json",
    ]),
    ("Shupian 全量", [
        "https://gh-proxy.com/https://gist.githubusercontent.com/Shupian0510/2d02c1377bcec7c4cbb4abdc7cee0baa/raw/libretv-33-sources.json",
        "https://gist.githubusercontent.com/Shupian0510/2d02c1377bcec7c4cbb4abdc7cee0baa/raw/libretv-33-sources.json",
    ]),
    ("LunaTV jin18", [
        "https://cdn.jsdelivr.net/gh/hafrey1/LunaTV-config@main/jin18.json",
        "https://raw.githubusercontent.com/hafrey1/LunaTV-config/main/jin18.json",
    ]),
    ("LunaTV 精简", [
        "https://cdn.jsdelivr.net/gh/hafrey1/LunaTV-config@main/jingjian.json",
    ]),
    ("haojun 双源", [
        "https://gh-proxy.com/https://raw.githubusercontent.com/haojun19980728-prog/libretv-source-list/main/libretv-sources.json",
    ]),
    ("ljfbin2 龙哥", [
        "https://cdn.jsdelivr.net/gh/ljfbin2/tv-sources@main/sources.json",
    ]),
    ("baihao 精选", [
        "https://gh-proxy.com/https://gist.githubusercontent.com/baihao1977/12904fa59f9786012153fd97e9ed380c/raw/libretv-sources.json",
    ]),
    ("静观TV 官方", [
        "https://cdn.jsdelivr.net/gh/wangshaojie/LibreTV-App@main/sources/latest.json",
    ]),
    ("gao 大合集", [
        "https://cdn.jsdelivr.net/gh/gaotianliuyun/gao@master/0821.json",
    ]),
    ("e915779 TVBox", [
        "https://cdn.jsdelivr.net/gh/e915779-rgb/libretv-sources@main/tvbox.json",
    ]),
]

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_FILE = os.path.join(ROOT_DIR, "merged.json")

PROBE_TIMEOUT = 8          # 单个源测活超时（秒）
PROBE_WORKERS = 40         # 并发数
MAX_VOD = 300              # 全量保留，不再按存活砍
MAX_LIVE = 50              # LibreTV 直播源上限
MIN_KEEP = 15              # 存活数低于此值视为异常，不覆盖旧文件

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0 Safari/537.36",
    "Accept": "application/json,*/*",
}

SSL_CTX = ssl.create_default_context()
SSL_CTX.check_hostname = False
SSL_CTX.verify_mode = ssl.CERT_NONE


def log(msg):
    print(msg, flush=True)


def http_get(url, timeout=25):
    req = urllib.request.Request(url, headers=UA)
    return urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX).read()


def fetch_sub(name, urls):
    """按顺序尝试多个镜像，第一个成功的就用。"""
    for url in urls:
        try:
            if url.startswith("http"):
                data = json.loads(http_get(url))
            else:
                with open(os.path.join(ROOT_DIR, url), encoding="utf-8") as f:
                    data = json.load(f)
            return data, url
        except Exception as e:
            log(f"  [{name}] 镜像失败 {type(e).__name__}: {url[:60]}")
    return None, None


# 源名称里出现这些词，判定为成人站（上游经常漏标 isAdult）
ADULT_NAME_HINTS = [
    "伦理", "福利", "无码", "有码", "里番", "黑料", "番号", "麻豆", "传媒",
    "swag", "91", "自拍", "偷拍", "擦边", "情色", "色情", "成人", "三级",
    "网红", "主播", "门事件", "cosplay", "黑丝",
    "黄色", "🔞", "夜色", "羞羞", "蜜桃", "果冻", "天美", "星空传媒",
]


def looks_adult(name, is_adult):
    if is_adult:
        return True
    low = (name or "").lower()
    return any(h in low for h in ADULT_NAME_HINTS)


def dedup_key(url):
    """去重键：忽略协议与 www，只比主机+路径。避免 http/https 双份。"""
    p = urllib.parse.urlparse(url)
    host = (p.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return host + (p.path or "") + ("?" + p.query if p.query else "")


def normalize(entry):
    """从各种格式里取出 (api_url, name, detail, isAdult)。"""
    if not isinstance(entry, dict):
        return None
    api = entry.get("url") or entry.get("api") or entry.get("api_url") or entry.get("baseUrl")
    if not isinstance(api, str) or not api.startswith("http"):
        return None
    url = api.strip().rstrip("/")
    name = (entry.get("name") or entry.get("title") or "").strip()
    return {
        "url": url,
        "key": dedup_key(url),
        "name": name,
        "detail": (entry.get("detail") or "").strip() or None,
        "isAdult": looks_adult(name, bool(entry.get("isAdult"))),
    }


def collect(data):
    """从一份订阅里取出所有点播条目（兼容 sources / api_site / TVBOX sites）。"""
    out = []
    for field in ("sources", "api_site", "sites"):
        val = data.get(field)
        if isinstance(val, dict):
            val = list(val.values())
        if not isinstance(val, list):
            continue
        for e in val:
            # TVBOX：只认 type=1（或省略 type 但地址像 Apple CMS）
            if field == "sites":
                t = str(e.get("type", "")) if isinstance(e, dict) else ""
                api = str(e.get("api", "")) if isinstance(e, dict) else ""
                if t not in ("", "0", "1"):
                    continue
                if t in ("", "0") and "api.php/provide/vod" not in api and "/provide/vod" not in api:
                    continue
                if e.get("searchable") in (0, "0", False):
                    continue
            item = normalize(e)
            if item:
                out.append(item)
    return out


def probe(item, timeout=None):
    """请求一次列表接口，能返回非空 list 就算存活。"""
    api = item["url"]
    sep = "&" if "?" in api else "?"
    url = f"{api}{sep}ac=videolist&pg=1"
    try:
        raw = http_get(url, timeout=timeout or PROBE_TIMEOUT)
        data = json.loads(raw)
        lst = data.get("list")
        if isinstance(lst, list) and lst:
            return item, len(lst)
    except Exception:
        pass
    return item, 0


def probe_live(item):
    """直播源：拉 M3U 前几 KB，含 #EXTM3U 即认为可用。"""
    try:
        req = urllib.request.Request(item["url"], headers=UA)
        with urllib.request.urlopen(req, timeout=PROBE_TIMEOUT, context=SSL_CTX) as r:
            head = r.read(4096).decode("utf-8", "ignore")
        if "#EXTM3U" in head:
            return item, True
    except Exception:
        pass
    return item, False


def main():
    t0 = time.time()
    vod, live = {}, {}

    log("=== 1/3 拉取上游订阅 ===")
    for name, urls in UPSTREAM:
        data, used = fetch_sub(name, urls)
        if not data:
            log(f"  {name}: 全部镜像失败，跳过")
            continue
        items = collect(data)
        new = 0
        for it in items:
            if it["key"] not in vod:
                vod[it["key"]] = it
                new += 1
        lv = data.get("liveSources") or data.get("lives") or []
        if isinstance(lv, dict):
            lv = list(lv.values())
        lnew = 0
        for e in lv:
            if not isinstance(e, dict):
                continue
            u = e.get("url")
            if isinstance(u, str) and u.startswith("http") and u not in live:
                live[u] = {
                    "url": u,
                    "name": (e.get("name") or "").strip() or "直播源",
                    "epg": (e.get("epg") or "").strip() or None,
                }
                lnew += 1
        log(f"  {name}: 点播 +{new}（去重后），直播 +{lnew}")

    log(f"\n去重合计: 点播 {len(vod)} 个, 直播 {len(live)} 组")

    log("\n=== 2/3 测活（这一步最慢，约 1-2 分钟）===")
    alive = []
    dead_items = []
    dead = 0
    done = 0
    total = len(vod)
    with ThreadPoolExecutor(PROBE_WORKERS) as ex:
        futs = [ex.submit(probe, it) for it in vod.values()]
        for f in as_completed(futs):
            item, cnt = f.result()
            done += 1
            if cnt:
                item["_count"] = cnt
                alive.append(item)
            else:
                dead += 1
                dead_items.append(item)
            if done % 20 == 0 or done == total:
                log(f"  进度 {done}/{total}  存活 {len(alive)}")

    # 第一轮失败的再给一次机会（很多源只是慢，不是真死）
    if dead_items:
        log(f"  二次复测 {len(dead_items)} 个慢源（超时放宽到 15s）...")
        rescue = []
        with ThreadPoolExecutor(20) as ex:
            for item, cnt in ex.map(lambda it: probe(it, 15), dead_items):
                if cnt:
                    item["_count"] = cnt
                    rescue.append(item)
        if rescue:
            alive.extend(rescue)
            dead -= len(rescue)
            log(f"  复测救回 {len(rescue)} 个")

    # 非成人源排前面，同组内按片数从多到少
    for it in vod.values():
        it.setdefault("_count", 0)
        it["_alive"] = it["_count"] > 0

    # 选源规则：非成人只留存活的；成人站（最后 14 个）不论死活全部保留
    normal_alive = sorted((x for x in vod.values() if x["_alive"] and not x["isAdult"]),
                          key=lambda x: -x["_count"])
    adults = sorted((x for x in vod.values() if x["isAdult"]),
                    key=lambda x: (not x["_alive"], -x["_count"]))
    alive = normal_alive + adults

    n_alive = sum(1 for x in alive if x["_alive"])
    n_adult = len(adults)
    n_adult_dead = sum(1 for x in adults if not x["_alive"])
    log(f"  保留 {len(alive)}/{total} 个：正常存活 {len(normal_alive)} + 成人站 {n_adult}"
        f"（其中失效 {n_adult_dead} 个也照样保留）")

    live_alive = []
    if live:
        with ThreadPoolExecutor(20) as ex:
            for item, ok in ex.map(probe_live, live.values()):
                if ok:
                    live_alive.append(item)
        log(f"  直播存活 {len(live_alive)}/{len(live)}")

    if n_alive < MIN_KEEP:
        log(f"\n!! 存活仅 {n_alive} 个（低于阈值 {MIN_KEEP}），判定为网络异常，"
            f"保留旧文件不覆盖。")
        sys.exit(1)

    log("\n=== 3/3 生成 merged.json ===")
    sources = []
    for it in alive[:MAX_VOD]:
        e = {"name": it["name"] or urllib.parse.urlparse(it["url"]).hostname, "url": it["url"]}
        if it.get("detail"):
            e["detail"] = it["detail"]
        if it.get("isAdult"):
            e["isAdult"] = True
        sources.append(e)

    lives = []
    for it in live_alive[:MAX_LIVE]:
        e = {"name": it["name"], "url": it["url"]}
        if it.get("epg"):
            e["epg"] = it["epg"]
        lives.append(e)

    tz = timezone(timedelta(hours=8))
    now = datetime.now(tz).strftime("%Y-%m-%d %H:%M")
    payload = {
        "name": f"全量源 ({len(sources)} 点播 / {len(lives)} 直播) · {now}",
        "version": 2,
        "sources": sources,
        "liveSources": lives,
    }

    with open(OUT_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)

    log(f"  写入 {OUT_FILE}")
    log(f"  点播 {len(sources)} 个，直播 {len(lives)} 组")
    log(f"  耗时 {time.time() - t0:.0f}s")

    # Actions 里输出摘要
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(f"## 合并完成 {now}\n\n")
            f.write(f"- 上游去重：点播 {len(vod)} / 直播 {len(live)}\n")
            f.write(f"- 测活存活：点播 **{len(sources)}** / 直播 **{len(lives)}**\n")
            f.write(f"- 失效剔除：{dead} 个点播源\n")
            f.write(f"- 耗时：{time.time() - t0:.0f} 秒\n")


if __name__ == "__main__":
    main()
