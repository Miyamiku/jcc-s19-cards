#!/usr/bin/env python3
"""抓取金铲铲之战阵容排行（dataj 金铲铲大数据站）。

站点 https://www.dataj.cc/comp 是服务端渲染的，页面 HTML 里直接内嵌了
每套阵容的完整统计（出场率 / 前四率 / 登顶率 / 平均名次 / 样本量 / 评级），
因此无需浏览器，纯 HTTP 即可，适合每日定时任务。

产出 sources/jcc/dataj_comps.json

用法：
  python fetch_dataj.py          抓取并落盘
  python fetch_dataj.py --dry    只打印
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

from jcc_season import current_season

BASE = Path(__file__).resolve().parent
OUT_DIR = BASE / "sources" / "jcc"
URL = "https://www.dataj.cc/comp"
URL_HERO = "https://www.dataj.cc/hero"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def log(msg: str) -> None:
    print(msg, flush=True)


def get(url: str, tries: int = 3, timeout: int = 40) -> str:
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": UA, "Referer": "https://www.dataj.cc/",
                "Accept": "text/html,application/xhtml+xml,*/*",
            })
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = e
            if i + 1 < tries:
                time.sleep(2 * (i + 1))
    raise RuntimeError(f"请求失败 {url}: {last}")


def _object_at(text: str, start: int) -> str:
    """从 start 处的 '{' 起，返回配平的 JSON 对象原文（字符串内的括号不算）。"""
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(text)):
        ch = text[i]
        if esc:
            esc = False
            continue
        if ch == "\\":
            esc = True
            continue
        if ch == '"':
            in_str = not in_str
            continue
        if in_str:
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    return ""


def parse_comps(html: str) -> list[dict]:
    """页面里的 RSC 负载是转义过的 JSON 串，先反转义再逐个对象解析。"""
    text = html.replace('\\"', '"').replace("\\\\", "\\")
    out: dict[str, dict] = {}
    for m in re.finditer(r'\{"compId":"', text):
        blob = _object_at(text, m.start())
        if not blob:
            continue
        try:
            o = json.loads(blob)
        except json.JSONDecodeError:
            continue
        if "compId" in o and "top4Rate" in o:
            out[str(o["compId"])] = o
    return list(out.values())


def parse_heroes(html: str) -> list[dict]:
    """英雄统计：每个对象以 heroId 开头，收集全部含 top4Rate 的条目。"""
    text = html.replace('\\"', '"').replace("\\\\", "\\")
    out: dict[int, dict] = {}
    for m in re.finditer(r'\{"heroId":\d+', text):
        blob = _object_at(text, m.start())
        if not blob:
            continue
        try:
            o = json.loads(blob)
        except json.JSONDecodeError:
            continue
        if o.get("name") and "top4Rate" in o:
            out[int(o["heroId"])] = o
    return list(out.values())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()

    log(f"抓取 {URL} …")
    html = get(URL)
    comps = parse_comps(html)
    if not comps:
        log("没有解析到阵容数据")
        return 1

    rows = []
    for o in comps:
        heroes = [{"name": h.get("heroName"), "carry": bool(h.get("isCarry")),
                   "sub": bool(h.get("isSubCarry")), "core": bool(h.get("isCore")),
                   "price": h.get("price"), "star": h.get("heroStarNum")}
                  for h in (o.get("heroes") or []) if h.get("heroName")]
        rows.append({
            "id": str(o.get("compId")),
            "name": (o.get("name") or "").strip(),
            "tier": (o.get("tier") or "").strip(),
            "top4": float(o.get("top4Rate") or 0),
            "win": float(o.get("topRate") or 0),
            "avg": float(o.get("avgPlacement") or 0),
            "useRate": float(o.get("pickRate") or 0),
            "samples": int(o.get("sampleCount") or 0),
            "traits": [t.get("name") for t in (o.get("traits") or []) if t.get("name")],
            "heroes": heroes,
            "equips": o.get("equips") or [],
            "conditions": o.get("conditions") or [],
        })
    rows.sort(key=lambda r: -r["top4"])

    total = sum(r["samples"] for r in rows)

    log(f"抓取 {URL_HERO} …")
    heroes = []
    try:
        for o in parse_heroes(get(URL_HERO)):
            heroes.append({
                "name": o["name"],
                "picture": o.get("picture"),
                "price": o.get("price"),
                "samples": int(o.get("sampleCount") or 0),
                "useRate": float(o.get("playRate") or 0),
                "avg": float(o.get("avgPlacement") or 0),
                "top4": float(o.get("top4Rate") or 0),
                "win": float(o.get("topRate") or 0),
                "threeStarRate": float(o.get("threeStarRate") or 0),
                "equips": [{"name": e.get("name"), "picture": e.get("picture"),
                            "useRate": e.get("playRate"), "samples": e.get("sampleCount")}
                           for e in (o.get("recommendedEquips") or [])[:3]],
            })
    except RuntimeError as e:
        log(f"英雄统计抓取失败（不影响阵容榜）：{e}")
    log(f"英雄统计 {len(heroes)} 条")
    if args.dry:
        for r in rows[:8]:
            print(f"  {r['tier']:1} {r['name'][:16]:18} 前四 {r['top4']:5.1f}%  "
                  f"登顶 {r['win']:5.1f}%  均名 {r['avg']:.2f}  "
                  f"出场 {r['useRate']:5.2f}%  样本 {r['samples']}")
        print(f"  共 {len(rows)} 套，样本合计 {total:,}")
        return 0

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "game": "金铲铲之战",
        "season": current_season(OUT_DIR / "meta.json"),
        "source": URL,
        "source_note": "dataj 金铲铲大数据站阵容排行，服务端渲染页面内嵌统计；出场率单位为 %",
        "fetched": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total_samples": total,
        "comps": rows,
    }
    (OUT_DIR / "dataj_comps.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    if heroes:
        (OUT_DIR / "dataj_heroes.json").write_text(
            json.dumps({"source": URL_HERO,
                        "fetched": payload["fetched"],
                        "heroes": heroes}, ensure_ascii=False, indent=1),
            encoding="utf-8")
    log(f"已写入 {OUT_DIR/'dataj_comps.json'}：{len(rows)} 套，样本合计 {total:,}")
    for r in rows[:5]:
        print(f"  1.{r['tier']} {r['name']}  前四 {r['top4']}%  登顶 {r['win']}%  "
              f"样本 {r['samples']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
