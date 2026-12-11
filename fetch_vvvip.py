#!/usr/bin/env python3
"""抓取「最强阵容推荐」(jccvvvip.com) 的金铲铲阵容与阵容码。

数据源：
  https://jccvvvip.com/comps
      页面把全部数据塞在 `window.__RQ_STATE__` 里（React Query 脱水状态），
      数组路径 json.queries.state.data.content.comps，纯 HTTP 即可拿到，
      不需要无头浏览器，也不受接口限流影响。

数据性质（重要，出图时要如实标注）：
  · sourceType = community-statistics  社区统计，sourceUrl 指向 dataj.cc 的原始阵容页，
    属于第三方统计的二次整理，数字不可当作独立样本。
  · sourceType = curated-guide         人工精选攻略，来自编辑整理的飞书文档，无对局样本。
  因此本源只用于两件事：① 拿「阵容码」（shareCode）供游戏内一键导入；
  ② 拿 tags / rating 作为打法与难度参考。统计口径一律以 dataj / datatft 为准。

产出：
  sources/jcc/vvvip_comps.json

用法：
  python fetch_vvvip.py
  python fetch_vvvip.py --dry    只打印，不写文件
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

from jcc_season import current_season

BASE = Path(__file__).resolve().parent
OUT_DIR = BASE / "sources" / "jcc"
PAGE = "https://jccvvvip.com/comps"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def log(msg: str) -> None:
    print(msg, flush=True)


def get(url: str, tries: int = 3, timeout: int = 40) -> str:
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": UA,
                "Accept": "text/html,application/xhtml+xml",
                "Accept-Language": "zh-CN,zh;q=0.9",
                "Referer": PAGE,
            })
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = e
            log(f"  请求失败（{i + 1}/{tries}）：{e}")
    raise RuntimeError(f"抓取失败：{last}")


def _cut_object(text: str, start: int) -> str:
    """从 start 处的 '{' 开始，按括号配平切出完整 JSON 对象（跳过字符串内括号）。"""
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


def parse_state(html: str) -> dict:
    """取出 window.__RQ_STATE__ 并解析为 dict。"""
    key = "window.__RQ_STATE__"
    i = html.find(key)
    if i < 0:
        raise RuntimeError("页面里没有 window.__RQ_STATE__，站点结构可能已改版")
    j = html.find("{", i)
    if j < 0:
        raise RuntimeError("__RQ_STATE__ 后面没有 JSON 对象")
    blob = _cut_object(html, j)
    if not blob:
        raise RuntimeError("__RQ_STATE__ JSON 括号未配平")
    return json.loads(blob)


def extract_comps(state: dict) -> list[dict]:
    """深挖 queries 里所有带 comps 数组的节点，合并去重。"""
    found: dict[str, dict] = {}

    def walk(node) -> None:
        if isinstance(node, dict):
            arr = node.get("content", {}).get("comps") if isinstance(
                node.get("content"), dict) else None
            if isinstance(arr, list) and arr and isinstance(arr[0], dict):
                for c in arr:
                    if c.get("id"):
                        found[c["id"]] = c
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(state)
    return list(found.values())


def norm(c: dict) -> dict:
    """压成出图需要的扁平结构。"""
    m = c.get("metrics") or {}
    heroes = c.get("coreHeroes") or []
    carry = c.get("mainCarry") or next(
        (h.get("name") for h in heroes if h.get("role") == "主C"), "")
    return {
        "id": c.get("id"),
        "name": (c.get("name") or "").strip(),
        "tier": c.get("tier") or "",
        "type": c.get("type") or "",
        "traits": c.get("traits") or [],
        "tags": c.get("tags") or [],
        "sourceType": c.get("sourceType") or "",
        "sourceUrl": c.get("sourceUrl") or "",
        "rating": c.get("rating"),
        "carry": carry,
        "heroes": [{"name": h.get("name"), "role": h.get("role"),
                    "items": h.get("items") or []} for h in heroes],
        "code": c.get("shareCode") or "",
        "top4": m.get("top4Rate"),
        "win": m.get("topRate"),
        "useRate": m.get("pickRate"),
        "samples": m.get("sampleCount"),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true", help="只打印，不写文件")
    args = ap.parse_args()

    log("读取 jccvvvip 阵容页…")
    html = get(PAGE)
    log(f"页面 {len(html):,} 字节")
    state = parse_state(html)
    raw = extract_comps(state)
    rows = [norm(c) for c in raw]
    rows.sort(key=lambda r: (-(r["rating"] or 0), -(r["samples"] or 0)))

    kind = {}
    for r in rows:
        kind[r["sourceType"]] = kind.get(r["sourceType"], 0) + 1
    withcode = sum(1 for r in rows if r["code"])
    log(f"解析到 {len(rows)} 套：" +
        "，".join(f"{k or '未知'} {v}" for k, v in sorted(kind.items())) +
        f"；含阵容码 {withcode} 套")

    if args.dry:
        for r in rows[:10]:
            print(f"  {r['tier']:3} {r['name'][:20]:22} {r['type'][:8]:10} "
                  f"主C {r['carry'][:8]:10} 样本 {r['samples'] or '-':>6} "
                  f"前四 {r['top4'] or '-':>6} 码 {'有' if r['code'] else '无'}")
        return 0

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "game": "金铲铲之战",
        "season": current_season(OUT_DIR / "meta.json"),
        "source": PAGE,
        "source_note": ("jccvvvip 最强阵容推荐，数据在 __RQ_STATE__ 内；"
                        "community-statistics 源自 dataj.cc，属二次整理，"
                        "仅用于阵容码与打法参考，统计口径以 dataj / datatft 为准"),
        "fetched": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "counts": kind,
        "with_code": withcode,
        "comps": rows,
    }
    out = OUT_DIR / "vvvip_comps.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"已写入 {out}（{len(rows)} 套，{out.stat().st_size / 1024:.0f} KB）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
