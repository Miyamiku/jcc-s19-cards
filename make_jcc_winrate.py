#!/usr/bin/env python3
"""生成金铲铲之战 S19 胜率榜一图流。

数据：
  sources/jcc/dataj_comps.json    dataj 金铲铲大数据 · 阵容排行（含样本量）
  sources/jcc/dataj_heroes.json   dataj 弈子统计（头像走官方 CDN）
  sources/jcc/h5data.json         官方静态包（弈子 / 羁绊成员表）
  sources/jcc/lineup.json         腾讯官方阵容库（评级对照）
  sources/jcc/trait.js            官方羁绊图标

口径：
  排序 = 登顶率的 Wilson 95% 置信下界（并列时看前四率下界，再比平均名次）
  仅统计样本 ≥ --min（默认 150 局）的阵容，避免小样本虚高。
  阵容名用统计源（dataj）原名，官方阵容库只作评级对照，改名为「官方同款」。

用法：
  python make_jcc_winrate.py               生成 金铲铲胜率榜_S19.png
  python make_jcc_winrate.py --min 300     改样本门槛
  python make_jcc_winrate.py --top 20      只出一半
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from tempfile import NamedTemporaryFile
from html import escape
from pathlib import Path

import jcc_render as M

BASE = Path(__file__).resolve().parent
SRC = BASE / "sources" / "jcc"

# 数据源名字与官方棋子名的差异
ALIAS = {
    "炼狱偶像": "地狱偶像",
    "烈娜塔戈拉斯克": "烈娜塔·戈拉斯克",
    "努努和威朗普": "努努和威朗普",
}


def load(name: str) -> dict:
    return json.loads((SRC / name).read_text(encoding="utf-8"))


def load_meta() -> dict:
    """赛季与版本，取自抓取时写下的 meta.json。"""
    try:
        return json.loads((SRC / "meta.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _chess_rows() -> list[dict]:
    """金铲铲 chess.js 的 data 是 dict（按星级分条），云顶那份是 list，两种都兼容。"""
    raw = json.loads((SRC / "chess.js").read_text(encoding="utf-8"))["data"]
    return list(raw.values()) if isinstance(raw, dict) else list(raw)


def build_index() -> tuple[dict, dict, dict, dict]:
    """返回 (弈子索引, 羁绊索引, 官方阵容, 羁绊成员表)。"""
    dataj_heroes = NameIndex({h["name"]: h for h in load("dataj_heroes.json")["heroes"]})

    chess = {}
    for row in _chess_rows():
        name = (row.get("name") or "").strip()
        if name and name not in chess:
            chess[name] = row

    traits = {}
    for row in json.loads((SRC / "trait.js").read_text(encoding="utf-8"))["data"].values():
        name = (row.get("name") or "").strip()
        if name and name not in traits:
            traits[name] = row

    official = []
    for c in load("lineup.json")["lineup_list"]:
        det = json.loads(c["detail"])
        names = {chess_id_name(chess, h.get("hero_id")) for h in det.get("hero_location") or []}
        names.discard(None)
        if names:
            official.append({"name": det.get("line_name") or "", "tier": c.get("quality") or "",
                              "heroes": names})
    return dataj_heroes, traits, {o["name"]: o for o in official}, _trait_members()


def norm(name: str) -> str:
    """去掉间隔号、空格与括号后缀，用来对齐不同站点/文件的写法差异。"""
    s = re.sub(r"[·・\s]", "", name or "")
    s = re.sub(r"\(.*?\)|（.*?）", "", s)
    return s


class NameIndex:
    """按归一化名字查表，兼容「烈娜塔·戈拉斯克 / 烈娜塔戈拉斯克」这类差异。"""

    def __init__(self, rows: dict[str, dict]):
        self.raw = rows
        self.norm = {}
        for k, v in rows.items():
            self.norm.setdefault(norm(k), v)

    def get(self, name: str) -> dict | None:
        return self.raw.get(name) or self.norm.get(norm(ALIAS.get(name, name)))


def chess_id_name(chess: dict, cid: str | None) -> str | None:
    """阵容详情里的 hero_id 是棋子的 tftHeroId，需按 id 反查名称。"""
    return _ID2NAME.get(str(cid)) if cid else None


_ID2NAME: dict[str, str] = {}


def _trait_members() -> dict[str, set[str]]:
    """羁绊名 -> 成员 chessId 集合（官方静态包，用于核对）。"""
    out: dict[str, set[str]] = {}
    for grp in ("races19", "jobs19"):
        for t in _H5[grp]:
            nm = ((t.get("searchNames") or {}).get("CN") or [""])[0]
            if nm:
                out.setdefault(nm, set()).update(str(x) for x in t.get("heros") or [])
    return out


_H5: dict = {}


def hero_img(name: str, dataj_heroes: NameIndex, chess: NameIndex) -> str:
    h = dataj_heroes.get(name)
    if h and h.get("picture"):
        return h["picture"]
    c = chess.get(name) or {}
    return c.get("picture") or ""


def trait_img(name: str, traits: dict) -> str:
    t = traits.get(name) or {}
    return t.get("picture") or ""


def wilson_lower(wins: float, n: int, z: float = 1.96) -> float:
    if n <= 0:
        return 0.0
    p = max(0.0, min(1.0, wins / n))
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5)
    return max(0.0, (c - m) / d)


def match_official(comp: dict, carry: str, official: dict) -> dict | None:
    """按「主 C 名出现在官方阵容名里 + 棋子集合 Jaccard ≥ 0.55」匹配官方同款。

    只按棋子集合匹配会误配（爵士系阵容棋子高度重叠），主 C 名是更硬的约束。
    """
    mine = {ALIAS.get(h["name"], h["name"]) for h in comp["heroes"]}
    best, best_j = None, 0.0
    for o in official.values():
        if carry and carry not in o["name"]:
            continue
        inter = len(mine & o["heroes"])
        union = len(mine | o["heroes"])
        j = inter / union if union else 0.0
        if j > best_j:
            best, best_j = o, j
    return best if best_j >= 0.55 else None


def prepare(min_n: int, source: dict) -> list[dict]:
    global _ID2NAME, _H5
    _H5 = load("h5data.json")
    for row in _chess_rows():
        for k in (row.get("id"), row.get("tftHeroId")):
            if k and row.get("name"):
                _ID2NAME.setdefault(str(k), row["name"])

    dataj_heroes, traits, official, _ = build_index()
    chess = {}
    for row in _chess_rows():
        name = (row.get("name") or "").strip()
        if name:
            chess.setdefault(name, row)
    chess_index = NameIndex(chess)

    comps = []
    for c in source["comps"]:
        if c["samples"] < min_n:
            continue
        carry = next((h for h in c["heroes"] if h.get("carry")), None)
        if not carry:
            carry = max(c["heroes"], key=lambda h: (h.get("price") or 0, h.get("core") or False))
        chips = [{"name": t, "img": trait_img(t, traits)} for t in c["traits"]]
        chips = [x for x in chips if x["img"]][:8]
        off = match_official(c, carry["name"], official)
        comps.append({
            "id": c["id"],
            "name": c["name"],
            "offName": off["name"] if off else "",
            "offTier": off["tier"] if off else "",
            "tier": c["tier"],
            "size": len(c["heroes"]),
            "carry": carry["name"],
            "carryImg": hero_img(carry["name"], dataj_heroes, chess_index),
            "traits": chips,
            "avg": c["avg"],
            "top4": c["top4"] / 100,
            "win": c["win"] / 100,
            "useRate": c["useRate"] / 100,
            "samples": c["samples"],
        })

    if not comps:
        return []
    for c in comps:
        c["_lb"] = wilson_lower(c["top4"] * c["samples"], c["samples"])
        c["_winLb"] = wilson_lower(c["win"] * c["samples"], c["samples"])
    # 按登顶率置信下界排序，下界相同再看前四率下界与平均名次
    comps.sort(key=lambda c: (-c["_winLb"], -c["_lb"], c["avg"]))
    return comps


COLS = "30px 46px 1fr 208px 76px 76px 76px 108px"


def table(comps: list[dict], metric: str) -> str:
    head = ('<div class="row hd" style="grid-template-columns:%s">'
            '<div></div><div></div><div>阵容</div><div>羁绊</div>'
            '<div style="text-align:right">平均名次</div>'
            '<div style="text-align:right">前四率</div>'
            '<div style="text-align:right">登顶率</div>'
            '<div style="text-align:right">登场率 / 样本</div></div>' % COLS)
    rows = []
    for i, c in enumerate(comps):
        trs = "".join('<img src="%s" alt="%s" title="%s">' % (escape(t["img"]), escape(t["name"]),
                                                              escape(t["name"]))
                      for t in c["traits"])
        meta = []
        if c["tier"]:
            meta.append("dataj %s" % c["tier"])
        if c["offTier"]:
            meta.append("官方 %s" % c["offTier"])
        meta.append("%d 人口" % c["size"])
        # 主名用官方阵容库的名字，官方没有对应阵容时退回统计源原名；
        # 两边名字不一样时把站点原名写进小字，保证榜单数字能按名字查回去
        title = c["name"]
        if c["offName"]:
            m = re.search(r"【(.+?)】", c["offName"])
            title = m.group(1) if m else c["offName"]
            if c["name"] and c["name"] != title:
                meta.append("站点 %s" % c["name"])
        rows.append(
            '<div class="row" style="grid-template-columns:%s">'
            '<div class="rk%s">%d</div>'
            '<div class="cf"><img src="%s" alt=""></div>'
            '<div><div class="nm">%s</div><div class="tg">%s</div></div>'
            '<div class="trs">%s</div>'
            '<div class="num">%.2f</div>'
            '<div class="num%s">%.1f%%<small>下界 %.1f%%</small></div>'
            '<div class="num%s">%.1f%%<small>下界 %.1f%%</small></div>'
            '<div class="num">%.2f%%<small>%s 局</small></div></div>'
            % (COLS, " t1" if i == 0 else "", i + 1, escape(c["carryImg"]), escape(title),
               "　·　".join(meta), trs, c["avg"], " em" if metric == "top4" else "",
               c["top4"] * 100, c["_lb"] * 100, " em" if metric == "win" else "",
               c["win"] * 100, c["_winLb"] * 100,
               c["useRate"] * 100, f"{c['samples']:,}"))
    return '<div class="tbl">%s%s</div>' % (head, "".join(rows))


def render_changes(meta, fetched, comps, metric, min_n, top, output):
    """同一抓取时间重复出图时复用快照，跨版本或口径不比较。"""
    version = str(meta.get("version") or "")
    if not fetched or not version:
        print("缺少统计时间或版本，跳过榜单变化。")
        return
    season = str(meta.get("season") or "")
    scope = re.sub(r"[^\w.-]", "_", f"{season}-{version}-{metric}-{min_n}-{top}")
    history = BASE / ".cache" / "rankings" / scope
    history.mkdir(parents=True, exist_ok=True)
    rows = [{"id": str(c["id"]), "name": c["name"], "win": c["win"], "samples": c["samples"]}
            for c in comps]
    stamp = re.sub(r"[^\w.-]", "_", fetched)
    path = history / f"{stamp}.json"
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=history, delete=False) as tmp:
        json.dump({"fetched": fetched, "rows": rows}, tmp, ensure_ascii=False)
    Path(tmp.name).replace(path)
    earlier = []
    for candidate in history.glob("*.json"):
        if candidate.stem < stamp:
            earlier.append(candidate)
    if not earlier:
        print(f"{metric} 榜已保存首份快照，下一次抓取后可生成同版本变化图。")
        return
    previous = json.loads(max(earlier).read_text(encoding="utf-8"))
    old = {row["id"]: (rank, row) for rank, row in enumerate(previous["rows"], 1)}
    body = []
    for rank, row in enumerate(rows, 1):
        prior = old.get(row["id"])
        movement, delta = "新上榜", "—"
        if prior:
            old_rank, old_row = prior
            diff = old_rank - rank
            movement = f"↑ {diff}" if diff > 0 else f"↓ {-diff}" if diff < 0 else "持平"
            delta = f'{(row["win"] - old_row["win"]) * 100:+.2f} pp'
        body.append(f'<tr><td>{rank}</td><td>{escape(row["name"])}</td><td>{movement}</td>'
                    f'<td>{row["win"]:.1%}（{delta}）</td><td>{row["samples"]:,}</td></tr>')
    name = "登顶榜" if metric == "win" else "稳定上分榜"
    html = (
        '<style>table{width:100%;border-collapse:collapse;background:#fff}'
        'td,th{text-align:left;padding:12px;border-bottom:1px solid #dce3ee}</style>'
        f'<div class="sheet"><div class="head"><h1>{name} · 同版本变化</h1>'
        f'<div class="sub">{escape(season)} · {escape(version)} · 样本 ≥ {min_n} · Top {top}'
        f'<br>{escape(previous["fetched"])} → {escape(fetched)} · dataj</div></div>'
        '<table><thead><tr><th>排名</th><th>阵容</th><th>名次变化</th>'
        '<th>登顶率（变化）</th><th>样本</th></tr></thead>'
        f'<tbody>{"".join(body)}</tbody></table></div>'
    )
    version_stamp = re.sub(r"[^\w.-]", "_", version)
    change_path = output.with_name(f"{output.stem}_{version_stamp}_{stamp}_同版本变化.png")
    M.render_png(M.page(html, 1000), change_path, 1000, 6000)
    print("变化图:", change_path)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min", type=int, default=150, help="样本门槛（局，默认 150）")
    ap.add_argument("--top", type=int, default=30, help="最多展示几套")
    ap.add_argument("--out", default="", help="指定单张榜单的文件名")
    ap.add_argument("--metric", choices=("win", "top4", "both"), default="win")
    args = ap.parse_args()
    if args.metric == "both" and args.out:
        ap.error("--out 仅用于单张榜单")
    if args.min < 1 or args.top < 1:
        ap.error("--min 和 --top 必须大于零")

    source = load("dataj_comps.json")
    comps = prepare(args.min, source)
    if not comps:
        print(f"没有样本 ≥ {args.min} 局的阵容，调低 --min")
        return 1
    metrics = ("win", "top4") if args.metric == "both" else (args.metric,)
    fetched = source.get("fetched") or ""
    meta = load_meta()
    for metric in metrics:
        ordered = comps if metric == "win" else sorted(
            comps, key=lambda c: (-c["_lb"], -c["_winLb"], c["avg"]))
        render_ranking(ordered[:args.top], metric, meta, fetched, args)
    return 0


def render_ranking(comps, metric, meta, fetched, args):
    total = sum(c["samples"] for c in comps)
    matched = sum(1 for c in comps if c["offTier"])

    season = meta.get("season") or "S19"
    name = "登顶榜" if metric == "win" else "稳定上分榜"
    basis = "登顶率" if metric == "win" else "前四率"
    label = " ".join(x for x in (
        season, meta.get("season_name") or "",
        f"v{meta.get('version')}" if meta.get("version") else "") if x)
    head = ('<div class="head"><h1>金铲铲之战 %s %s</h1>'
            '<div class="sub">数据源 <b>dataj 金铲铲大数据</b>（%d 套 · 入榜样本 %s 局）'
            '　·　评级对照 <b>腾讯官方阵容库</b>（%d 套已匹配）<br>'
            '仅统计样本 ≥ <b>%d</b> 局的阵容，按 <b>%s</b>的 Wilson 95%% 置信下界排序；'
            '小样本虚高会被下界压下去<br>赛季 <b>%s</b>'
            '（腾讯配置原文 %s） · 统计时间 %s</div></div>'
            % (season, name, len(comps), f"{total:,}", matched, args.min, basis, label,
               meta.get("season_official") or "S20", escape(fetched or "未知")))
    foot = ('数据来源：dataj 金铲铲大数据站阵容排行（铂金及以上口径，样本量取自站点原始字段）'
            '· 羁绊图标与棋子头像取自腾讯官方资料库 · 腾讯官方阵容库按「主 C 名 + 棋子集合 '
            'Jaccard ≥ 55%」匹配，匹配时同时展示统计源名称。'
            '<br>小样本阵容登顶率波动大，表中已给出置信下界；跨版本的数值不可直接横比。')
    body = '<div class="sheet">%s%s<div class="foot">%s</div></div>' % (head, table(comps, metric), foot)
    default_name = "胜率榜" if metric == "win" and args.metric == "win" else name
    png = BASE / (args.out or f"金铲铲{default_name}_{season}.png")
    M.render_png(M.page(body, 1160), png, 1160, 6000)
    render_changes(meta, fetched, comps, metric, args.min, args.top, png)
    print(f"胜率榜: {png}")
    for i, c in enumerate(comps[:10]):
        print("  %2d. %-24s dataj %s / 官方 %s  前四 %.1f%%  登顶 %.1f%%  均名 %.2f  样本 %d"
              % (i + 1, (c["offName"] or c["name"])[:22], c["tier"] or "-", c["offTier"] or "-",
                 c["top4"] * 100, c["win"] * 100, c["avg"], c["samples"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
