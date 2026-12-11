#!/usr/bin/env python3
"""抓取 datatft 金铲铲站的静态数据包（h5-data-cn-*.json）。

这个包是 CDN 上的静态 JSON，纯 HTTP 可取，用途是把 datatft 的弈子 key
（如 DA_Seraphine19_Indie）对上官方资料库的中文名与羁绊，供交叉校验复用。

关于该站的阵容榜：`/comps` 已改为签名接口 + 空壳 SPA，DOM 里没有卡片节点；
`/units` 同样（2026-12-11 用无头 Chrome 渲染 1 MB DOM，零数据卡片）。
所以这里**只取静态包**，不碰阵容榜，也不依赖浏览器——换台机器照样能跑。
阵容统计口径仍以 dataj 为准。

产出：sources/jcc/h5data.json

用法：
  python fetch_h5data.py          抓取并落盘
  python fetch_h5data.py --dry    只抓不写，打印规模
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import netutil
from jcc_season import current_season

BASE = Path(__file__).resolve().parent
OUT_DIR = BASE / "sources" / "jcc"
SITE = "https://jcc.datatft.com"
COMPS_PAGE = SITE + "/comps"
HEADERS = {"Referer": COMPS_PAGE}

H5_RE = re.compile(r"h5-data-cn-[A-Za-z0-9_-]+\.json")


def log(msg: str) -> None:
    print(msg, flush=True)


def _stamp(value) -> str:
    """站点给的是毫秒时间戳，换成人能读的日期。"""
    try:
        return datetime.fromtimestamp(int(value) / 1000).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError, OSError):
        return "未知"


def pick(data: dict, prefix: str) -> tuple[dict, str]:
    """按前缀取集合。

    静态包的键名带赛季号（heros19 / races19 / jobs19），下个赛季会变成 20，
    写死就会在换季时静默取到空字典。这里按前缀匹配，优先带数字的完整键。
    """
    hits = [k for k in data if k.startswith(prefix)]
    if not hits:
        return {}, ""

    def rank(k: str) -> tuple[int, int]:
        m = re.search(r"(\d+)$", k)
        # 带赛季号且数字更大的优先（换季时旧键可能还残留），无号键垫底
        return (1, int(m.group(1))) if m else (0, 0)

    hits.sort(key=rank, reverse=True)
    return data.get(hits[0]) or {}, hits[0]


def h5_url() -> str:
    """页面模板里写着当前静态包文件名，抓一次 HTML 就能拿到，不用猜版本号。"""
    html = netutil.http_get(COMPS_PAGE, HEADERS)
    names = sorted(set(H5_RE.findall(html)))
    if not names:
        raise netutil.FetchError(COMPS_PAGE, "页面里找不到 h5-data-cn-*.json 引用，站点结构已变更")
    return f"{SITE}/assets/{names[-1]}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true", help="只抓不写，打印规模")
    args = ap.parse_args()

    url = h5_url()
    log(f"静态包 {url.split('/')[-1]}")
    data = json.loads(netutil.http_get(url, HEADERS))

    heroes, hero_key = pick(data, "heros")
    races, race_key = pick(data, "races")
    jobs, job_key = pick(data, "jobs")
    if not heroes:
        raise netutil.FetchError(
            url, f"静态包里找不到 heros* 集合（现有键：{', '.join(list(data)[:8])}），"
                 "站点可能改了结构，未写入以免覆盖旧快照")
    log(f"  弈子 {len(heroes)}（{hero_key}）/ 种族 {len(races)}（{race_key}）"
        f" / 职业 {len(jobs)}（{job_key}）"
        f" · 数据库更新 {_stamp(data.get('databaseUpdateTime'))}")

    if args.dry:
        return 0

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "season": current_season(OUT_DIR / "meta.json"),
        "source": url,
        "source_note": "datatft 金铲铲站静态数据包（CDN JSON，无需签名/浏览器）",
        "fetched": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        **data,
    }
    (OUT_DIR / "h5data.json").write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    log(f"已写入 {OUT_DIR / 'h5data.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
