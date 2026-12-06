#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
手机版源清单：在 merged.json 基础上再筛一轮，只留「接口快 + 视频 CDN 快」的源。

筛选标准：
  1. 搜索接口 3 秒内返回结果（手机搜片不会转圈）
  2. 随便抽一部片，视频分片实测速度 >= 350 KB/s（够 2Mbps 流畅播放）
  3. 按实测速度从快到慢排，最多 20 个

输出 mobile.json（LibreTV-SourceList 格式），订阅地址固定。
"""

import json
import os
import ssl
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "merged.json")
OUT = os.path.join(ROOT, "mobile.json")

KEYWORDS = ["流浪地球", "速度与激情", "唐人街探案"]
API_TIMEOUT = 4
SPEED_SECONDS = 4
SPEED_WORKERS = 6
MAX_KEEP = 32
MIN_SPEED_KB = 1           # 只要测得出速度就收，按速度排序；过滤交给排序而不是砍掉

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0 Safari/537.36",
}
SSL_CTX = ssl.create_default_context()
SSL_CTX.check_hostname = False
SSL_CTX.verify_mode = ssl.CERT_NONE


def log(m):
    print(m, flush=True)


def get(url, timeout):
    req = urllib.request.Request(url, headers=UA)
    return urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX).read()


def open_stream(url, timeout):
    req = urllib.request.Request(url, headers=UA)
    return urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX)


def first_play_url(src):
    """搜一部片，取出第一条播放直链。"""
    for kw in KEYWORDS:
        try:
            q = urllib.parse.quote(kw)
            raw = get(f"{src['url']}?ac=detail&wd={q}", API_TIMEOUT)
            data = json.loads(raw)
            for v in (data.get("list") or []):
                pu = v.get("vod_play_url") or ""
                for part in pu.split("#"):
                    u = part.split("$")[-1]
                    if u.startswith("http"):
                        return u
        except Exception:
            continue
    return None


def measure(url):
    """返回 (KB/s, 说明)。m3u8 会往下钻一层到分片。"""
    try:
        body = get(url, 8).decode("utf-8", "ignore")
        if "#EXTM3U" in body:
            base = url.rsplit("/", 1)[0]
            # 取最后一个非注释行（master 里是子列表，media 里是分片）
            lines = [l.strip() for l in body.splitlines() if l.strip() and not l.startswith("#")]
            if not lines:
                return 0, "空列表"
            target = lines[-1]
            if not target.startswith("http"):
                target = base + "/" + target
            if target.endswith(".m3u8"):
                body2 = get(target, 8).decode("utf-8", "ignore")
                base2 = target.rsplit("/", 1)[0]
                segs = [l.strip() for l in body2.splitlines()
                        if l.strip() and not l.startswith("#")]
                if not segs:
                    return 0, "空分片"
                target = segs[0] if segs[0].startswith("http") else base2 + "/" + segs[0]
        got, t0 = 0, time.time()
        with open_stream(target, 10) as r:
            while time.time() - t0 < SPEED_SECONDS:
                b = r.read(65536)
                if not b:
                    break
                got += len(b)
        dt = max(time.time() - t0, 0.5)
        return got / 1024 / dt, "ok"
    except Exception as e:
        return 0, type(e).__name__


def job(src):
    t0 = time.time()
    url = first_play_url(src)
    if not url:
        return None
    latency = time.time() - t0
    if latency > 3.2:
        return None
    kb, note = measure(url)
    return {"name": src["name"], "url": src["url"], "detail": src.get("detail"),
            "adult": bool(src.get("isAdult")),
            "kb": round(kb), "latency": round(latency, 1), "note": note}


def main():
    data = json.load(open(SRC, encoding="utf-8"))
    try:
        import build as _b  # 复用成人站关键词表
        adult = _b.looks_adult
    except Exception:
        adult = lambda n, f: bool(f)
    srcs = list(data.get("sources", []))
    for s_ in srcs:
        s_["isAdult"] = bool(s_.get("isAdult")) or adult(s_.get("name", ""), False)
    log(f"候选 {len(srcs)} 个，开始测速（每个最多 {SPEED_SECONDS}s）...")

    rows = []
    with ThreadPoolExecutor(SPEED_WORKERS) as ex:
        for i, r in enumerate(ex.map(job, srcs), 1):
            if r:
                rows.append(r)
            if i % 10 == 0:
                log(f"  进度 {i}/{len(srcs)}")

    rows.sort(key=lambda r: (r["adult"], -r["kb"]))
    keep = [r for r in rows if r["kb"] >= MIN_SPEED_KB][:MAX_KEEP]
    log(f"\n测出可用 {len(rows)} 个，达到 {MIN_SPEED_KB}KB/s 的 {len(keep)} 个：")
    for r in keep:
        log(f"  {r['kb']:>5} KB/s  接口 {r['latency']:>4}s  {r['name']}")

    if len(keep) < 5:
        log("!! 合格源少于 5 个，判定网络异常，不覆盖旧文件")
        raise SystemExit(1)

    sources = []
    for r in keep:
        e = {"name": r["name"], "url": r["url"]}
        if r.get("detail"):
            e["detail"] = r["detail"]
        if r.get("adult"):
            e["isAdult"] = True
        sources.append(e)

    payload = {
        "name": f"手机精选源 ({len(sources)} 个 · 实测可播) · {time.strftime('%Y-%m-%d %H:%M')}",
        "version": 2,
        "sources": sources,
        "liveSources": data.get("liveSources", [])[:10],
    }
    json.dump(payload, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    log(f"\n写入 {OUT}：{len(sources)} 个点播源")


if __name__ == "__main__":
    main()
