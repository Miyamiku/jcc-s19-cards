#!/usr/bin/env python3
"""抓取金铲铲之战国服阵容统计榜（datatft 金铲铲站）。

数据源：
  https://jcc.datatft.com/comps          阵容榜页面（前端渲染，含前四率/登顶率等）
  https://jcc.datatft.com/assets/h5-data-cn-19-*.json
                                         官方静态数据包：94 个弈子的 chessId / 羁绊 / 属性

该站接口带签名头（nonce / signature / t），直接请求会返回 42000，因此改用
无头 Chrome 渲染页面后解析 DOM，拿到与页面完全一致的数字。

现状（2026-12-11 实测）：阵容榜页已切成签名接口 + 空壳 SPA，渲染出的 DOM 里
没有 comp-component 卡片，阵容榜抓不到；静态数据包 h5data.json 仍可正常更新。
阵容统计口径以 dataj 为准，本源的阵容榜视为「未接入」，见 README。

产出：
  sources/jcc/h5data.json   静态数据包（弈子字典，供阵容/属性比对复用）
  sources/jcc/comps.json    阵容榜快照（仅在站点恢复卡片渲染时写出）

用法：
  python fetch_jcc_comps.py           抓取并落盘
  python fetch_jcc_comps.py --dry      只抓不写文件，打印前几套
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

from jcc_season import current_season

BASE = Path(__file__).resolve().parent
OUT_DIR = BASE / "sources" / "jcc"
SITE = "https://jcc.datatft.com"
COMPS_PAGE = SITE + "/comps"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
CHROME = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
]


def log(msg: str) -> None:
    print(msg, flush=True)


def get(url: str, tries: int = 3, timeout: int = 40) -> str:
    """带退避重试的 GET。"""
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": UA,
                "Referer": COMPS_PAGE,
                "Accept": "text/html,application/json,*/*",
            })
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = e
            if i + 1 < tries:
                time.sleep(2 * (i + 1))
    raise RuntimeError(f"请求失败 {url}: {last}")


def find_chrome() -> str:
    for c in CHROME:
        if Path(c).exists():
            return c
    raise RuntimeError("未找到 Chrome / Edge，无法渲染阵容榜页面")


PROFILE = BASE / ".chrome-prof"


def render_dom(url: str, wait_ms: int = 30000, tries: int = 3) -> str:
    """用无头 Chrome 渲染 SPA 并把最终 DOM 打出来。

    必须复用同一个持久化配置目录：站点会给首次访问的新身份限流，
    只渲染骨架不出数据；保持 cookie / did 后即可正常拿到列表。
    """
    PROFILE.mkdir(exist_ok=True)
    last = 0
    for i in range(tries):
        cmd = [find_chrome(), "--headless=new", "--disable-gpu", "--no-sandbox",
               "--disable-crashpad", f"--user-data-dir={PROFILE}",
               f"--virtual-time-budget={wait_ms}", "--dump-dom", url]
        p = subprocess.run(cmd, capture_output=True, timeout=240)
        dom = p.stdout.decode("utf-8", "replace")
        if "comp-component" in dom:
            return dom
        last = len(dom)
        if i + 1 < tries:
            log(f"  未渲染出卡片（{last} 字节），{8 * (i + 1)} 秒后重试…")
            time.sleep(8 * (i + 1))
    raise RuntimeError(f"页面未渲染出阵容卡片（{last} 字节），站点可能限流，稍后再试")


# ---------------------------------------------------------------- 解析

def parse_cards(dom: str) -> list[dict]:
    parts = dom.split('class="comp-component"')[1:]
    out = []
    for p in parts:
        t = re.search(r'comp-title">([^<]+)<', p)
        if not t:
            continue
        tier = re.search(r'map-item-level tier-([a-z])', p)
        stats = dict(re.findall(
            r'statictics-item-label">([^<]+)</div>'
            r'<div class="statictics-item-num"[^>]*>([^<]+)<', p))
        tags = re.findall(r'comp-tag[^>]*>([^<]+)<', p)
        heroes = sorted({int(x) for x in re.findall(r'heros/default/(\d+)\.jpg', p)})

        seg = p[p.find('trait-wrapper'):][:6000]
        traits = [{"key": k, "num": int(n)} for k, n in re.findall(
            r'custom-trait-([A-Za-z0-9_]+)"></use></svg></i>'
            r'<div class="trait-level">(\d+)</div>', seg)]

        out.append({
            "title": t.group(1).strip(),
            "tier": tier.group(1).upper() if tier else "",
            "tags": [x.strip() for x in tags if x.strip()],
            "heroes": heroes,
            "traits": traits,
            "stats": stats,
        })
    return out


def pct(s: str) -> float | None:
    s = (s or "").strip().replace("%", "")
    try:
        return float(s)
    except ValueError:
        return None


def h5_url(html: str) -> str:
    """从页面内联脚本里取当前赛季静态数据包地址（哈希会随版本变）。"""
    m = re.search(r'"(/assets/h5-data-cn-19-[A-Za-z0-9_-]+\.json)"', html)
    if not m:
        raise RuntimeError("页面里没找到 h5-data 静态包地址")
    return SITE + m.group(1)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true", help="只打印，不写文件")
    args = ap.parse_args()

    log("读取阵容榜页面…")
    html = get(COMPS_PAGE)
    h5 = h5_url(html)
    log(f"静态数据包: {h5.split('/')[-1]}")

    # 静态包先落地：阵容榜抓不到时，h5data 仍能更新给别处复用
    log("下载静态数据包…")
    data = json.loads(get(h5))
    heroes = data.get("heros19") or data.get("heros") or []
    if not heroes or not (data.get("races19") or data.get("jobs19")):
        log("!! 静态包结构异常（缺 heros19 / races19），保留旧快照不写")
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "h5data.json").write_text(
        json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    log(f"已写入 h5data.json（{len(heroes)} 个棋子 / "
        f"{len(data.get('races19') or [])} 种族 / {len(data.get('jobs19') or [])} 职业）")

    log("渲染阵容榜 DOM（无头 Chrome，约 20 秒）…")
    try:
        dom = render_dom(COMPS_PAGE)
    except RuntimeError as exc:
        log(f"!! 阵容榜抓取失败：{exc}")
        log("   站点已改为签名接口 + 空壳页，DOM 里没有 comp-component 卡片；")
        log("   阵容统计仍以 dataj 为准（fetch_dataj.py），此源保持未接入状态。")
        return 1
    cards = parse_cards(dom)
    if not cards:
        log(f"!! DOM 渲染成功（{len(dom)} 字节）但未解析出阵容卡片，站点结构可能已变更")
        return 1
    log(f"解析到 {len(cards)} 套阵容")

    rows = []
    for c in cards:
        st = c["stats"]
        top4, win = pct(st.get("前四率", "")), pct(st.get("登顶率", ""))
        avg, use = pct(st.get("平均排名", "")), pct(st.get("出场率", ""))
        if top4 is None or win is None or avg is None:
            continue
        rows.append({
            **c,
            "top4": top4, "win": win, "avg": avg, "useRate": use or 0.0,
        })

    if args.dry:
        for r in rows[:8]:
            print(f"  {r['tier'] or '-':2} {r['title'][:24]:26} "
                  f"前四 {r['top4']:.1f}%  登顶 {r['win']:.1f}%  "
                  f"均名 {r['avg']:.2f}  出场 {r['useRate']}")
        return 0

    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    payload = {
        "game": "金铲铲之战",
        "season": current_season(OUT_DIR / "meta.json"),
        "source": COMPS_PAGE,
        "source_note": "datatft 金铲铲站阵容榜，默认口径（铂金及以上 / 最近 5 天），无头 Chrome 渲染后解析",
        "fetched": stamp,
        "database_update": data.get("databaseUpdateTime"),
        "comps": rows,
    }
    (OUT_DIR / "comps.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"已写入 {OUT_DIR/'comps.json'}（{len(rows)} 套）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
