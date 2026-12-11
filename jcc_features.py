#!/usr/bin/env python3
"""金铲铲之战 S19 · 查询与出图功能。

  python jcc_features.py info 阿狸         棋子/羁绊/装备/海克斯 效果查询
  python jcc_features.py guide 琴女17       阵容攻略（组成/装备/海克斯/节奏/站位）
  python jcc_features.py detail 琴女17      单阵容详细图
  python jcc_features.py hot --n 12         热门阵容图（每张 6 套，分页 _p1/_p2）
  python jcc_features.py random             随机一套热门阵容详细图
"""

from __future__ import annotations

import argparse
import json
import random
import re
from html import escape
from pathlib import Path

import jcc_render as M

BASE = Path(__file__).resolve().parent
SRC = BASE / "sources" / "jcc"

# 统计源叫法 → 官方叫法
NAME_ALIAS = {
    "炼狱偶像": "地狱偶像",
    "烈娜塔戈拉斯克": "烈娜塔·戈拉斯克",
    "塔莉娅": "塔莉垭",
}

STAR_PREFIX = {"1": 1, "2": 2, "3": 3, "4": 4}


def load(name: str):
    p = SRC / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def norm(s: str) -> str:
    s = (s or "").strip()
    return NAME_ALIAS.get(s, s)


# ---------------------------------------------------------------- 索引

class Index:
    def __init__(self) -> None:
        chess = (load("chess.js") or {}).get("data") or {}
        self.chess_by_id: dict[str, dict] = dict(chess)
        # 名字 → 1 星条目
        self.chess_by_name: dict[str, dict] = {}
        for cid, row in chess.items():
            if str(cid)[0] != "1":
                continue
            self.chess_by_name.setdefault(norm(row.get("name")), row)

        self.traits: dict[str, list[dict]] = {}
        for row in ((load("trait.js") or {}).get("data") or {}).values():
            self.traits.setdefault(norm(row.get("name")), []).append(row)
        for rows in self.traits.values():
            rows.sort(key=lambda r: int(r.get("level") or 0))

        self.equips: dict[str, dict] = {}
        for row in ((load("equip.js") or {}).get("data") or {}).values():
            self.equips.setdefault(norm(row.get("name")), row)
            self.equips.setdefault(str(row.get("id")), row)

        self.hexes: dict[str, dict] = {}
        for row in ((load("hex.js") or {}).get("data") or {}).values():
            self.hexes.setdefault(norm(row.get("name")), row)
            self.hexes.setdefault(str(row.get("id")), row)

        self.official: list[dict] = []
        for c in (load("lineup.json") or {}).get("lineup_list") or []:
            try:
                det = json.loads(c.get("detail") or "{}")
            except json.JSONDecodeError:
                continue
            self.official.append({"raw": c, "det": det,
                                  "name": det.get("line_name") or "",
                                  "tier": c.get("quality") or ""})

        self.dataj: list[dict] = (load("dataj_comps.json") or {}).get("comps") or []
        self.vvvip: list[dict] = (load("vvvip_comps.json") or {}).get("comps") or []

    # -- 棋子
    def unit(self, cid: str) -> dict | None:
        return self.chess_by_id.get(str(cid))

    def unit_name(self, cid: str) -> str:
        row = self.unit(cid)
        return norm(row.get("name")) if row else str(cid)

    def unit_star(self, cid: str) -> int:
        return STAR_PREFIX.get(str(cid)[:1], 1)

    def unit_icon(self, cid: str) -> str:
        row = self.unit(cid) or {}
        return row.get("picture_little") or row.get("picture") or ""

    # -- 装备 / 海克斯
    def equip_name(self, eid: str) -> str:
        row = self.equips.get(str(eid)) or {}
        return row.get("name") or ""

    def equip_icon(self, eid: str) -> str:
        row = self.equips.get(str(eid)) or {}
        return row.get("picture_little") or row.get("picture") or ""

    def hex_name(self, hid: str) -> str:
        row = self.hexes.get(str(hid)) or {}
        return row.get("name") or ""

    def hex_icon(self, hid: str) -> str:
        row = self.hexes.get(str(hid)) or {}
        return row.get("picture_little") or row.get("icon") or ""

    # -- 匹配阵容
    def find_official(self, kw: str) -> dict | None:
        kw = kw.strip()
        if not kw:
            return None
        exact = [c for c in self.official if kw in c["name"]]
        if exact:
            exact.sort(key=lambda c: (len(c["name"]), c["name"]))
            return exact[0]
        return None

    def find_dataj(self, kw: str) -> dict | None:
        kw = kw.strip()
        if not kw:
            return None
        hit = [c for c in self.dataj if kw in (c.get("name") or "")]
        if not hit:
            return None
        hit.sort(key=lambda c: -(c.get("samples") or 0))
        return hit[0]

    def find_vvvip(self, kw: str) -> dict | None:
        hit = [c for c in self.vvvip if kw in (c.get("name") or "")]
        if not hit:
            return None
        hit.sort(key=lambda c: -(c.get("samples") or 0))
        return hit[0]

    def merge_stats(self, name: str) -> dict:
        """把 dataj / vvvip 的统计挂到官方阵容名上。"""
        for c in self.dataj:
            if norm(c.get("name")) == norm(name) or (c.get("name") or "") in name:
                return {"top4": c.get("top4"), "win": c.get("win"),
                        "samples": c.get("samples"), "src": "dataj"}
        for c in self.vvvip:
            if norm(c.get("name")) == norm(name) or (c.get("name") or "") in name:
                return {"top4": c.get("top4"), "win": c.get("win"),
                        "samples": c.get("samples"), "src": "jccvvvip"}
        return {}


# ---------------------------------------------------------------- info

def cmd_info(idx: Index, kw: str) -> int:
    kw = kw.strip()
    if not kw:
        print("用法：python jcc_features.py info 名字")
        return 1

    # 棋子
    for name, row in idx.chess_by_name.items():
        if kw == name or kw in name:
            price = row.get("price") or "?"
            lines = [f"【{name}】{price}费 金铲铲之战 S19",
                     f"技能：{row.get('skillName') or '—'}",
                     (row.get("skillDesc") or "").strip()]
            hp = row.get("initHP")
            lines.append(
                f"属性：生命 {hp}｜攻击 {row.get('initAttackDamage')}｜护甲 {row.get('armor')}｜"
                f"魔抗 {row.get('magicResist')}｜攻速 {row.get('attackSpeed')}｜射程 {row.get('attackRange')}｜"
                f"法力 {row.get('initMP')}/{row.get('maxMP')}")
            # 羁绊
            traits = [t for t, rows in idx.traits.items()
                      if any(m.get("name") == name for m in _trait_members(idx, t))]
            if traits:
                lines.append("羁绊：" + " / ".join(traits))
            print("\n".join(lines))
            return 0

    # 羁绊
    for name, rows in idx.traits.items():
        if kw == name or kw in name:
            lines = [f"【{name}】羁绊 · 金铲铲之战 S19"]
            for r in rows:
                lv = r.get("level") or "?"
                num = r.get("num") or ""
                desc = (r.get("realDesc") or r.get("desc") or "").strip()
                lines.append(f"({lv}) {('需 ' + num + ' 人口 · ') if num else ''}{desc}")
            members = [n for n in idx.chess_by_name if name in _trait_names_of(idx, n)]
            if members:
                lines.append("相关棋子：" + "、".join(members[:12]))
            print("\n".join(lines))
            return 0

    # 装备
    for name, row in idx.equips.items():
        if not name or name.isdigit():
            continue
        if kw == name or kw in name:
            print(f"【{name}】装备 · {row.get('type') or ''}\n"
                  f"{(row.get('basicDesc') or '').strip()}\n{(row.get('desc') or '').strip()}")
            return 0

    # 海克斯
    for name, row in idx.hexes.items():
        if not name or name.isdigit():
            continue
        if kw == name or kw in name:
            print(f"【{name}】海克斯 · {row.get('level') or ''} 阶\n{(row.get('desc') or '').strip()}")
            return 0

    print(f"没找到「{kw}」，试试 python jcc.py list 看阵容，或换个名字")
    return 1


def _trait_members(idx: Index, trait: str) -> list[dict]:
    out = []
    for n, row in idx.chess_by_name.items():
        if trait in _trait_names_of(idx, n):
            out.append(row)
    return out


def _trait_names_of(idx: Index, unit_name: str) -> list[str]:
    row = idx.chess_by_name.get(unit_name)
    if not row:
        return []
    # species / class 可能是 "509|511" 复合值，需拆分后再与 checkId 比对
    ids: list[str] = []
    for i in (row.get("species"), row.get("class")):
        if i and str(i) not in ("-1", "0"):
            ids += [x for x in str(i).split("|") if x and x not in ("-1", "0")]
    names = []
    for tname, rows in idx.traits.items():
        for r in rows:
            if str(r.get("checkId")) in ids:
                names.append(tname)
                break
    return names


# ---------------------------------------------------------------- guide

def _comp_units(idx: Index, det: dict) -> list[dict]:
    """取阵容最终成型的棋子列表（最高等级那一档）。"""
    level_map = det.get("levelMap") or {}
    best = []
    for lv in sorted(level_map, key=lambda x: int(x)):
        if level_map[lv]:
            best = level_map[lv]
    if not best:
        best = det.get("hero_location") or []
    units = []
    for u in best:
        cid = u.get("hero_id") or ""
        equips = [e for e in str(u.get("equipment_id") or "").split(",") if e]
        units.append({
            "id": cid,
            "name": idx.unit_name(cid),
            "star": idx.unit_star(cid),
            "carry": bool(u.get("is_carry_hero")),
            "loc": u.get("location") or "",
            "equips": equips,
        })
    return units


def cmd_guide(idx: Index, kw: str) -> int:
    off = idx.find_official(kw)
    dj = idx.find_dataj(kw)
    vv = idx.find_vvvip(kw)

    if not off and not dj and not vv:
        print(f"没找到「{kw}」，先 python jcc.py list 看阵容名")
        return 1

    name = (off or {}).get("name") or (dj or {}).get("name") or (vv or {}).get("name")
    title = name if name.startswith("【") else f"【{name}】"
    print(f"{title} ｜ 金铲铲之战 S19 攻略")

    stats = idx.merge_stats(name)
    if stats.get("top4") is not None:
        print(f"数据：前四 {stats['top4']:.1f}% · 登顶 {stats.get('win') or 0:.1f}% · "
              f"样本 {stats.get('samples') or 0:,}（{stats.get('src')}）")

    if off:
        det = off["det"]
        units = _comp_units(idx, det)
        if units:
            print("\n【组成】")
            print("、".join(f"{u['name']}{'（主C）' if u['carry'] else ''}" for u in units))
        if det.get("early_info"):
            print(f"\n【前期】{det['early_info']}")
        if det.get("d_time"):
            print(f"\n【节奏】{det['d_time']}")
        if det.get("equipment_info"):
            print(f"\n【装备】{det['equipment_info']}")
        if det.get("hex_info"):
            print(f"\n【海克斯】{det['hex_info']}")
        if det.get("location_info"):
            print(f"\n【站位】{det['location_info']}")
        if det.get("enemy_info"):
            print(f"\n【注意】{det['enemy_info']}")
        code = det.get("shareCode")
        if code:
            print(f"\n【阵容码】{code}")
    elif dj:
        print("\n【组成】" + "、".join(
            f"{h['name']}{'（主C）' if h.get('carry') else ''}" for h in dj.get("heroes", [])))
        print("（这套只有统计源，没有官方攻略文本）")
    elif vv:
        print("\n【组成】" + "、".join(
            f"{h['name']}（{h.get('role') or '工具人'}）" for h in vv.get("heroes", [])))
        if vv.get("code"):
            print(f"\n【阵容码】{vv['code']}")
    return 0


# ---------------------------------------------------------------- 出图

CSS = """
*{box-sizing:border-box;margin:0;padding:0}
body{background:#fff7fa;font-family:'HarmonyHeiTi','Noto Sans CJK SC',sans-serif;color:#3c3237}
.card{width:1100px;margin:0 auto;background:#fff;border-radius:28px;padding:36px 40px;
box-shadow:0 6px 30px rgba(220,150,180,.18)}
.head{display:block;border-bottom:3px solid #f8bbd0;padding-bottom:18px}
.head .line{display:flex;align-items:center;gap:16px}
.head h1{font-size:34px;color:#8e2451;font-weight:700;line-height:1.3}
.tier{background:#e91e63;color:#fff;border-radius:12px;padding:6px 16px;font-size:26px;font-weight:700}
.stats{margin-top:8px;text-align:right;font-size:21px;color:#a05070}
.stats b{font-size:23px;color:#c2185b}
.sec{margin-top:24px;font-size:22px;font-weight:700;color:#8e2451}
.chips{display:flex;flex-wrap:wrap;gap:10px;margin-top:12px}
.chip{display:flex;align-items:center;gap:8px;background:#ffeef4;border-radius:12px;padding:8px 14px;font-size:22px}
.chip img{width:38px;height:38px;border-radius:8px;object-fit:cover}
.units{display:grid;grid-template-columns:repeat(5,1fr);gap:12px;margin-top:12px}
.u{background:#fff5f8;border-radius:16px;padding:10px;text-align:center;position:relative}
.u img{width:78px;height:78px;border-radius:12px;object-fit:cover}
.u .n{font-size:21px;margin-top:6px;font-weight:600}
.u .cost{font-size:17px;color:#b06a86}
.u .star{color:#e6a700;font-size:18px}
.u.carry{outline:3px solid #e91e63}
.u .eq{display:flex;gap:4px;justify-content:center;margin-top:6px}
.u .eq img{width:30px;height:30px;border-radius:6px}
.board{display:grid;grid-template-columns:repeat(7,1fr);gap:6px;margin-top:12px;background:#f6e7ee;padding:10px;border-radius:16px}
.cell{height:88px;border-radius:10px;background:#fff;display:flex;align-items:center;justify-content:center}
.cell img{width:74px;height:74px;border-radius:10px;object-fit:cover}
.txt{font-size:21px;line-height:1.7;color:#4a3b42;margin-top:10px;white-space:pre-wrap}
.code{margin-top:20px;background:#f3e5f5;border-radius:12px;padding:14px 18px;font-size:20px;word-break:break-all;color:#6a1b9a}
.foot{margin-top:22px;font-size:17px;color:#b39aa5;text-align:right}
"""


def _unit_card(u: dict, idx: Index) -> str:
    eq = "".join(f'<img src="{escape(idx.equip_icon(e))}">' for e in u["equips"] if idx.equip_icon(e))
    star = "★" * u["star"] if u["star"] else ""
    price = (idx.unit(u["id"]) or {}).get("price") or "?"
    return (f'<div class="u{" carry" if u["carry"] else ""}">'
            f'<img src="{escape(idx.unit_icon(u["id"]))}">'
            f'<div class="n">{escape(u["name"])}</div>'
            f'<div class="cost">{price}费 <span class="star">{star}</span></div>'
            f'{("<div class=eq>" + eq + "</div>") if eq else ""}</div>')


def _board(units: list[dict], idx: Index) -> str:
    cells = ["<div class='cell'></div>"] * 28
    for u in units:
        m = re.match(r"(\d+)\s*,\s*(\d+)", str(u.get("loc") or ""))
        if not m:
            continue
        r, c = int(m.group(1)) - 1, int(m.group(2)) - 1
        if 0 <= r < 4 and 0 <= c < 7:
            cells[r * 7 + c] = (f"<div class='cell'><img src='{escape(idx.unit_icon(u['id']))}'></div>")
    return "<div class='board'>" + "".join(cells) + "</div>"


def _render_comp(idx: Index, off: dict, out: Path) -> Path:
    det = off["det"]
    name = off["name"]
    units = _comp_units(idx, det)
    stats = idx.merge_stats(name)

    chips = ""
    for t in _comp_traits(idx, det, units):
        row = (idx.traits.get(t) or [{}])[0]
        chips += (f'<div class="chip"><img src="{escape(row.get("picture") or "")}">'
                  f'{escape(t)}</div>')

    tier = off.get("tier") or ""
    stat_html = ""
    if stats.get("top4") is not None:
        stat_html = (f'<div class="stats">前四 <b>{stats["top4"]:.1f}%</b>'
                     f' · 登顶 {stats.get("win") or 0:.1f}%'
                     f' · 样本 {stats.get("samples") or 0:,}</div>')

    blocks = [f'<div class="card"><div class="head"><div class="line"><h1>{escape(name)}</h1>'
              f'{f"<span class=tier>{escape(tier)}</span>" if tier else ""}</div>{stat_html}</div>']
    if chips:
        blocks.append(f'<div class="sec">羁绊</div><div class="chips">{chips}</div>')
    blocks.append('<div class="sec">成型棋子</div><div class="units">'
                  + "".join(_unit_card(u, idx) for u in units) + "</div>")
    blocks.append('<div class="sec">站位</div>' + _board(units, idx))

    if det.get("early_info"):
        blocks.append(f'<div class="sec">前期过渡</div><div class="txt">{escape(det["early_info"])}</div>')
    if det.get("d_time"):
        blocks.append(f'<div class="sec">升级节奏</div><div class="txt">{escape(det["d_time"])}</div>')
    if det.get("equipment_info"):
        blocks.append(f'<div class="sec">装备优先级</div><div class="txt">{escape(det["equipment_info"])}</div>')
    if det.get("hex_info"):
        blocks.append(f'<div class="sec">海克斯</div><div class="txt">{escape(det["hex_info"])}</div>')
    if det.get("location_info"):
        blocks.append(f'<div class="sec">站位要点</div><div class="txt">{escape(det["location_info"])}</div>')
    if det.get("shareCode"):
        blocks.append(f'<div class="code">阵容码：{escape(det["shareCode"])}</div>')
    blocks.append('<div class="foot">数据来源：腾讯官方金铲铲阵容库 · 金铲铲之战 S19</div></div>')

    html = f"<style>{CSS}</style>" + "".join(blocks)
    M.render_png(M.page(html, 1180), out, 1180, 4600)
    return out


def _comp_traits(idx: Index, det: dict, units: list[dict]) -> list[str]:
    seen: list[str] = []
    for u in units:
        for t in _trait_names_of(idx, u["name"]):
            if t not in seen:
                seen.append(t)
    # 用阵容名里的羁绊优先排序
    name = det.get("line_name") or ""
    seen.sort(key=lambda t: (t not in name, -len(t)))
    return seen


def cmd_detail(idx: Index, kw: str, out: str = "") -> int:
    """单阵容详细图：套用云顶详细卡模板（jcc_hot.build_detail）。"""
    import jcc_hot
    jcc_hot.build_detail(kw, out)
    return 0


def cmd_random(idx: Index) -> int:
    pool = [c for c in idx.official if idx.merge_stats(c["name"])]
    if not pool:
        pool = idx.official
    off = random.choice(pool)
    return cmd_detail(idx, off["name"])


def cmd_hot(idx: Index, n: int = 12) -> int:
    """热门阵容图：套用云顶模板（jcc_hot.py），每张 6 套。"""
    import jcc_hot
    jcc_hot.build_hot(n)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="金铲铲查询与出图")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("info"); p.add_argument("kw")
    p = sub.add_parser("guide"); p.add_argument("kw")
    p = sub.add_parser("detail"); p.add_argument("kw"); p.add_argument("--out", default="")
    sub.add_parser("random")
    p = sub.add_parser("hot"); p.add_argument("--n", type=int, default=12)

    args = ap.parse_args()
    idx = Index()
    if args.cmd == "info":
        return cmd_info(idx, args.kw)
    if args.cmd == "guide":
        return cmd_guide(idx, args.kw)
    if args.cmd == "detail":
        return cmd_detail(idx, args.kw, args.out)
    if args.cmd == "random":
        return cmd_random(idx)
    if args.cmd == "hot":
        return cmd_hot(idx, args.n)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
