#!/usr/bin/env python3
"""金铲铲之战 S19 · 热门阵容图（完全套用云顶热门阵容图模板）。

版式与 tft-s19-cards/make_hot_comp_image.py 一致：
每张图 2 列 × 3 行共 6 套，卡片含
  标题行（排名 / 阵容名 / 成型等级 / 全部棋子头像）
  羁绊 chips
  站位六边形棋盘 + 核心装备 + 关键棋子（三星）+ 等级节奏 + 推荐海克斯
  国服表现（dataj 统计：前四 / 登顶 / 均名 / 样本）

数据：sources/jcc/dataj_comps.json（统计排序）
      sources/jcc/lineup.json（官方站位 / 装备 / 等级 / 海克斯）
      chess.js / trait.js / equip.js / hex.js（图标与名称）

运行：python jcc_hot.py [--n 12]
"""

from __future__ import annotations

import json
import re
from html import escape
from pathlib import Path

import jcc_features as F
import jcc_render as M

BASE = Path(__file__).resolve().parent
ROWS, COLS = 4, 7
HEX_W, HEX_H, HEX_GAP = 41, 47, 3

# ---------------------------------------------------------------- 样式

HOT_CSS = M.CSS + """
.hotwrap{padding:28px 26px 24px}
.hothead{display:flex;align-items:flex-end;justify-content:space-between;gap:20px;
  margin-bottom:18px;padding-bottom:14px;border-bottom:2px solid var(--line)}
.hothead h1{font-size:28px;letter-spacing:.5px}
.hothead .sub{color:var(--ink-2);font-size:13px;margin-top:7px;line-height:1.7}
.hothead .sub b{color:var(--ink)}
.legend{display:flex;gap:14px;flex:none;font-size:12px;color:var(--ink-2)}
.legend span{display:inline-flex;align-items:center;gap:6px}
.legend i{width:11px;height:11px;border-radius:4px;display:block}
.legend .cn{background:var(--accent)}

.grid{display:grid;grid-template-columns:repeat(2,1fr);gap:14px}
.hc{background:var(--panel);border:1px solid var(--line);border-radius:18px;padding:15px;
  display:flex;flex-direction:column;gap:11px;
  box-shadow:0 1px 0 #fff inset,0 10px 26px -18px rgba(190,110,130,.6)}
.hc .hd{display:flex;gap:10px;align-items:center;height:58px}
.hc .rk{flex:none;width:30px;height:30px;border-radius:9px;background:#f3c3cd;color:#6d3d49;
  display:grid;place-items:center;font-size:13px;font-weight:700}
.hc .rk.t1{background:var(--accent);color:#fff}
.hc .ttl{flex:none;width:318px;height:52px;display:flex;flex-direction:column;
  justify-content:center}
.hc .ttl .nm{font-size:15px;font-weight:680;line-height:1.35;max-height:41px;overflow:hidden;
  display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
.hc .ttl .mt{color:var(--ink-3);font-size:11px;margin-top:2px;white-space:nowrap}
.hc .roster{flex:1;min-width:0;display:flex;justify-content:flex-end;gap:4px}
.hc .ru{position:relative;width:40px;flex:none}
.hc .ru .im{width:40px;height:40px;border-radius:10px;overflow:hidden;display:block;
  border:1.5px solid var(--line);background:#f7dfe4}
.hc .ru .im.c1{border-color:#9a8f92}.hc .ru .im.c2{border-color:#57a67a}
.hc .ru .im.c3{border-color:#4f86c9}.hc .ru .im.c4{border-color:#a666cf}
.hc .ru .im.c5{border-color:#e0a23a}
.hc .ru .im.main{border-color:var(--accent);border-width:2px}
.hc .ru .im img{width:100%;height:100%;object-fit:cover;display:block}
.hc .ru .nm{font-size:9px;color:var(--ink-2);text-align:center;margin-top:2px;
  line-height:1.2;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.hc .ru .stars{top:-3px}
.hc .ru .stars i{filter:drop-shadow(0 0 1px rgba(60,30,40,.75))}
.hc .traits{display:flex;flex-wrap:wrap;gap:5px;height:54px;align-content:flex-start;overflow:hidden}
.hc .tr{display:inline-flex;align-items:center;gap:4px;padding:2px 8px 2px 4px;
  border:1px solid var(--line);border-radius:999px;background:#fdeef1;font-size:11px;
  white-space:nowrap}
.hc .tr img{width:17px;height:17px;display:block;border-radius:50%;background:#6b4a53;padding:2px}
.hc .tr i{font-style:normal;color:var(--ink-3)}
.hc .mid{display:flex;gap:15px;align-items:stretch;height:322px}
.hc .boardcol{flex:none;width:358px;display:flex;flex-direction:column;gap:6px}
.hc .infocol{flex:1;min-width:0;display:flex;flex-direction:column;gap:8px;
  justify-content:space-between}
.hc .src{font-size:10px;color:var(--ink-3);text-align:center;line-height:1.4;
  height:14px;white-space:nowrap}
.hc .src.warn{color:#c98a4b}
.hc .board .tag{font-size:9px}
.hc .sec{font-size:11px;height:17px;flex:none}
.hc .equips{gap:5px;height:86px;flex:none}
.hc .eq .who{width:74px;font-size:11px}
.hc .eq .its img{width:24px;height:24px;border-radius:6px}

.ph{border:1px dashed var(--line);border-radius:10px;background:#fffcfd;color:var(--ink-3);
  font-size:11px;display:grid;place-items:center;text-align:center;line-height:1.5}
.ph.tall{height:100%}

.mini{display:grid;grid-template-columns:repeat(2,1fr);gap:6px;height:92px;flex:none}
.mk{position:relative;display:flex;align-items:center;gap:7px;border:1px solid var(--line);
  border-radius:10px;padding:5px 7px;background:#fffcfd}
.mk img{width:30px;height:30px;border-radius:7px;display:block;background:#f7dfe4;flex:none}
.mk .kn{font-size:11px;font-weight:600;line-height:1.3}
.mk .ks{font-size:10px;color:var(--ink-3);white-space:nowrap}

.lvbox{display:flex;flex-direction:column;gap:5px;flex:1;min-height:0;justify-content:center}
.lv{display:flex;align-items:center;gap:8px;font-size:11px;color:var(--ink-2)}
.lv b{flex:none;width:36px;font-weight:600;color:var(--ink-3)}
.lv.on b{color:var(--accent)}
.lv .bar{flex:1;height:5px;border-radius:3px;background:#f5d9df;overflow:hidden}
.lv .bar span{display:block;height:100%;background:#f0b6bf}
.lv.on .bar span{background:var(--accent)}
.lv .pc{flex:none;width:34px;text-align:right;font-variant-numeric:tabular-nums}
.lv .av{flex:none;width:62px;text-align:right;font-size:10px;color:var(--ink-3);
  font-variant-numeric:tabular-nums}
.augs{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;height:38px;flex:none}
.ag{display:flex;align-items:center;gap:6px;border:1px solid var(--line);
  border-radius:10px;padding:5px 7px;background:#fffcfd}
.ag img{width:24px;height:24px;border-radius:6px;display:block;background:#f7dfe4;flex:none}
.ag .an{font-size:11px;line-height:1.25}
.ag .aa{font-size:10px;color:var(--ink-3)}

.stars{position:absolute;left:0;right:0;top:3px;display:flex;justify-content:center;gap:1.5px;
  z-index:3;pointer-events:none}
.stars i{display:block;width:var(--s);height:var(--s);clip-path:polygon(
  50% 0,61% 35%,98% 35%,68% 57%,79% 91%,50% 70%,21% 91%,32% 57%,2% 35%,39% 35%)}
.stars i.on{background:#ffd24a}
.stars i.off{background:rgba(255,255,255,.45)}

.dual{display:grid;grid-template-columns:1fr;gap:8px;height:100px;flex:none}
.dcol{border:1px solid var(--line);border-radius:12px;padding:8px 10px;background:#fffcfd;
  display:flex;flex-direction:column}
.dcol .dh{display:flex;align-items:center;gap:6px;font-size:11px;color:var(--ink-2);
  font-weight:600;margin-bottom:6px;white-space:nowrap}
.dcol .dh i{width:8px;height:8px;border-radius:3px;display:block;flex:none}
.dcol.cn .dh i{background:var(--accent)}
.dcol .dh em{font-style:normal;color:var(--ink-3);font-weight:400;margin-left:auto;
  font-size:10px;white-space:nowrap}
.dcol .nums{display:grid;grid-template-columns:repeat(4,1fr);gap:4px}
.dcol .n .k{font-size:10px;color:var(--ink-3);white-space:nowrap}
.dcol .n .v{font-size:15px;font-weight:680;line-height:1.25;font-variant-numeric:tabular-nums}
.dcol .bar{height:3px;border-radius:2px;background:#f5d9df;margin-top:5px;overflow:hidden}
.dcol .bar span{display:block;height:100%;background:var(--accent)}
.foot{color:var(--ink-3);font-size:11px;line-height:1.7;margin-top:14px}
.foot b{color:var(--ink-2)}
.board{width:100%}
"""


# ---------------------------------------------------------------- 工具

def star_html(n, size=8):
    if not n:
        return ""
    out = ['<span class="stars" style="--s:%dpx">' % size]
    for i in range(3):
        out.append('<i class="%s"></i>' % ("on" if i < n else "off"))
    return "".join(out) + "</span>"


def board_html(cells, main=None, w=HEX_W, h=HEX_H, gap=HEX_GAP, pad=13, labels=False):
    pitch_y = h * 0.75 + gap
    inner_h = pitch_y * (ROWS - 1) + h
    html = '<div class="board" style="height:%dpx">' % (inner_h + pad * 2)
    if labels:
        html += '<span class="front">敌方 ▲</span><span class="back">我方 ▼</span>'
    for r in range(ROWS):
        for c in range(COLS):
            x = c * (w + gap) + ((w + gap) / 2 if r % 2 else 0) + pad
            html += ('<div class="hex" style="left:%dpx;top:%dpx;width:%dpx;height:%dpx"></div>'
                     % (x, r * pitch_y + pad, w, h))
    for u in cells:
        x = u["col"] * (w + gap) + ((w + gap) / 2 if u["row"] % 2 else 0) + pad
        cls = "unit c%d" % u["cost"] + (" main" if main and u["name"] == main else "")
        html += ('<div class="%s" style="left:%dpx;top:%dpx;width:%dpx;height:%dpx">'
                 '<img src="%s" alt="">'
                 '<span class="shade"></span><span class="tag">%s</span>%s</div>'
                 % (cls, x, u["row"] * pitch_y + pad, w, h, u["img"], u["name"],
                    star_html(u.get("star"), 8)))
    return html + "</div>"


def line_traits(det: dict) -> list[str]:
    """从官方 line_name 解析羁绊顺序：'【高能萨勒芬妮】5高能流行2奥术师2编舞师'。"""
    name = det.get("line_name") or ""
    m = re.match(r"【[^】]*】(.*)", name)
    rest = m.group(1) if m else name
    return [t for _, t in re.findall(r"(\d+)([^\d]+)", rest) if t.strip()]


def jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def eq_row(who, items):
    if not items:
        return '<div class="eq"><span class="who">%s</span><span class="none">无装备统计</span></div>' % who
    icons = "".join('<img src="%s" alt="%s" title="%s">' % (x["img"], x["name"], x["name"])
                    for x in items)
    return '<div class="eq"><span class="who">%s</span><span class="its">%s</span></div>' % (who, icons)


# ---------------------------------------------------------------- 数据

def auto_layout(units, carry):
    """无官方站位时：前排（4 行）4 个，其余放 1 行。"""
    cells = []
    for i, u in enumerate(units):
        if i < 4:
            cells.append(dict(u, row=3, col=1 + i * 2 if i * 2 < COLS else COLS - 1))
        else:
            j = i - 4
            cells.append(dict(u, row=0, col=1 + (j * 2) % COLS))
    return cells


def trait_levels(idx: F.Index, names: set[str]) -> list[dict]:
    """按阵容棋子计算每个羁绊激活档位。"""
    out = []
    for tname, rows in idx.traits.items():
        n = sum(1 for nm in names if tname in F._trait_names_of(idx, nm))
        if n <= 0:
            continue
        hit = None
        for r in rows:
            try:
                need = int(str(r.get("num") or 0).split("/")[0] or 0)
            except ValueError:
                continue
            if need and n >= need:
                hit = (r, need)
        if hit:
            r, need = hit
            out.append({"name": tname, "num": n, "need": need,
                        "img": r.get("picture") or ""})
    out.sort(key=lambda x: (-x["need"], -x["num"], x["name"]))
    return out


def build_comps(idx: F.Index, n: int = 12):
    total = 0
    try:
        total = int((F.load("dataj_comps.json") or {}).get("total_samples") or 0)
    except Exception:
        total = 0
    ranked = [c for c in idx.dataj if (c.get("samples") or 0) >= 150]
    ranked.sort(key=lambda c: -(c.get("top4") or 0))
    ranked = ranked[:n]

    official = []
    for o in idx.official:
        det = o["det"]
        names = {F.norm(idx.unit_name(u.get("hero_id"))) for u in det.get("hero_location") or []}
        if names:
            official.append((o, names))

    comps = []
    for c in ranked:
        names = {F.norm(h["name"]) for h in c.get("heroes", [])}
        best, score = None, 0.0
        for o, onames in official:
            s = jaccard(names, onames)
            if s > score:
                best, score = o, s
        c["_off"] = best if score >= 0.5 else None
        c["_score"] = score
        c["_total"] = total
        comps.append(c)
    return comps


def comp_card(idx: F.Index, c: dict, pos: int) -> str:
    off = c.get("_off")
    det = off["det"] if off else {}
    line_name = det.get("line_name") or c.get("name") or ""

    # 名称：去掉官方标题里的【】前缀与羁绊描述
    m = re.match(r"【([^】]+)】", line_name)
    title = m.group(1) if m else line_name
    title = title.strip() or (c.get("name") or "")

    # 官方站位 → 棋盘
    board = []
    if det.get("hero_location"):
        for u in det["hero_location"]:
            mm = re.match(r"(\d+)\s*,\s*(\d+)", str(u.get("location") or ""))
            if not mm:
                continue
            row, col = int(mm.group(1)) - 1, int(mm.group(2)) - 1
            if not (0 <= row < ROWS and 0 <= col < COLS):
                continue
            cid = u.get("hero_id") or ""
            row_ch = idx.unit(cid) or {}
            board.append({
                "name": F.norm(idx.unit_name(cid)),
                "img": idx.unit_icon(cid),
                "cost": int(row_ch.get("price") or 1),
                "row": row, "col": col,
                "star": 0,
            })
    auto = False
    if not board:
        auto = True
        units = []
        for h in c.get("heroes", []):
            row_ch = idx.chess_by_name.get(F.norm(h["name"])) or {}
            units.append({"name": F.norm(h["name"]),
                          "img": row_ch.get("picture_little") or row_ch.get("picture") or "",
                          "cost": int(row_ch.get("price") or h.get("price") or 1)})
        board = auto_layout(units, c.get("carry"))

    # 三星标记：只标三星（dataj star==3 或官方 level_3_heros）
    lv3 = {str(x) for x in (det.get("level_3_heros") or "").split(",") if x}
    three = {F.norm(h["name"]) for h in c.get("heroes", []) if int(h.get("star") or 0) >= 3}
    if det.get("hero_location"):
        for u in det["hero_location"]:
            if str(u.get("hero_id")) in lv3:
                three.add(F.norm(idx.unit_name(u.get("hero_id"))))
    for u in board:
        u["star"] = 3 if u["name"] in three else 0

    # 主 C
    carry = None
    for h in c.get("heroes", []):
        if h.get("carry"):
            carry = F.norm(h["name"])
            break
    if not carry and board:
        carry = board[0]["name"]

    # 羁绊
    names = {u["name"] for u in board}
    all_traits = trait_levels(idx, names)
    traits = [t for t in all_traits if t["num"] >= 2] or all_traits[:4]
    traits = traits[:8]

    # 核心装备：dataj equips（heroId → 名字，equipId → 图标）
    eq_by_hero: dict[str, list[dict]] = {}
    for e in c.get("equips") or []:
        hid = str(e.get("heroId") or "")
        # dataj 的 heroId 不带星级前缀（1554），chess 表里是 11554
        hname = F.norm(idx.unit_name(hid)) if idx.unit(hid) else F.norm(idx.unit_name("1" + hid))
        erow = idx.equips.get(str(e.get("equipId"))) or {}
        if not hname or not erow:
            continue
        eq_by_hero.setdefault(hname, []).append(
            {"name": erow.get("name") or "", "img": erow.get("picture_little") or erow.get("picture") or ""})
    order = [carry] + [h["name"] for h in sorted(
        c.get("heroes", []), key=lambda h: (not h.get("sub"), not h.get("core")))]
    seen, rows = set(), []
    for nm in order:
        nm = F.norm(nm)
        if nm in seen or nm not in eq_by_hero:
            continue
        seen.add(nm)
        rows.append((("主C " if nm == carry else "副C ") + nm, eq_by_hero[nm]))
    if not rows and det.get("equipment_order"):
        items = []
        for eid in str(det["equipment_order"]).split(","):
            erow = idx.equips.get(eid) or {}
            if erow.get("name"):
                items.append({"name": erow["name"], "img": erow.get("picture_little") or ""})
        if items:
            rows.append(("优先装备", items[:6]))
    while len(rows) < 3:
        rows.append(("", []))
    eq_html = '<div class="equips">' + "".join(
        eq_row(who, items) if who else '<div class="eq"></div>' for who, items in rows[:3]) + "</div>"

    # 关键棋子：三星棋子
    key_cells = []
    for u in board:
        if u["star"] == 3:
            key_cells.append(
                '<div class="mk"><img src="%s" alt="">%s<div><div class="kn">%s</div>'
                '<div class="ks">需 3 星 · %s 费</div></div></div>'
                % (u["img"], star_html(3, 7), u["name"], u["cost"]))
    if len(key_cells) < 4:
        shown = {u["name"] for u in board if u["star"] == 3}
        for h in sorted(c.get("heroes", []),
                        key=lambda h: (not h.get("carry"), not h.get("core"), not h.get("sub"))):
            if len(key_cells) >= 4:
                break
            nm = F.norm(h["name"])
            if nm in shown or not (h.get("carry") or h.get("core") or h.get("sub")):
                continue
            shown.add(nm)
            row_ch = idx.chess_by_name.get(nm) or {}
            tag = "主C" if h.get("carry") else ("核心" if h.get("core") else "副C")
            key_cells.append(
                '<div class="mk"><img src="%s" alt=""><div><div class="kn">%s</div>'
                '<div class="ks">%s · 2 星即可 · %s 费</div></div></div>'
                % (row_ch.get("picture_little") or "", nm, tag, h.get("price") or "?"))
    if not key_cells:
        extra_html = ('<div class="sec">关键棋子</div><div class="mini"><div class="ph" '
                      'style="grid-column:1/-1">暂无关键棋子数据</div></div>')
    else:
        while len(key_cells) < 4:
            key_cells.append('<div class="mk ph"></div>')
        extra_html = '<div class="sec">关键棋子</div><div class="mini">%s</div>' % "".join(key_cells[:4])

    # 等级节奏：官方 levelMap 各等级人口
    lm = det.get("levelMap") or {}
    lv_rows = []
    max_n = max((len(v) for v in lm.values()), default=0) or 1
    final_lv = 0
    for lv in sorted(lm, key=lambda x: int(x)):
        n_lv = len(lm[lv])
        if n_lv <= 0:
            continue
        final_lv = max(final_lv, int(lv))
    for lv in sorted(lm, key=lambda x: int(x)):
        n_lv = len(lm[lv])
        if n_lv <= 0:
            continue
        lv_rows.append(
            '<div class="lv%s"><b>%s 级</b>'
            '<div class="bar"><span style="width:%.0f%%"></span></div>'
            '<span class="pc">%d 人</span><span class="av">%s</span></div>'
            % (" on" if int(lv) == final_lv else "", lv, n_lv / max_n * 100, n_lv,
               "成型" if int(lv) == final_lv else "过渡"))
    if lv_rows:
        lvl_html = ('<div class="sec">等级节奏 <em>各等级在场人口</em></div>'
                    '<div class="lvbox">%s</div>' % "".join(lv_rows))
    else:
        lvl_html = ('<div class="sec">等级节奏</div><div class="lvbox">'
                    '<div class="ph tall">暂无等级数据</div></div>')

    # 推荐海克斯：官方 hexbuff.recomm
    aug_cells = []
    for hid in str((det.get("hexbuff") or {}).get("recomm") or "").split(","):
        if not hid:
            continue
        hrow = idx.hexes.get(hid) or {}
        if not hrow.get("name"):
            continue
        aug_cells.append(
            '<div class="ag">%s<div><div class="an">%s</div>'
            '<div class="aa">%s 阶</div></div></div>'
            % ('<img src="%s" alt="">' % (hrow.get("picture_little") or hrow.get("icon") or "")
               if (hrow.get("picture_little") or hrow.get("icon")) else "",
               hrow["name"], hrow.get("level") or "-"))
    if not aug_cells:
        aug_html = ('<div class="sec">推荐海克斯</div><div class="augs">'
                    '<div class="ph" style="grid-column:1/-1">暂无海克斯数据</div></div>')
    else:
        while len(aug_cells) < 3:
            aug_cells.append('<div class="ag ph"></div>')
        aug_html = '<div class="sec">推荐海克斯</div><div class="augs">%s</div>' % "".join(aug_cells[:3])

    # 国服表现（dataj）
    top4 = float(c.get("top4") or 0)
    win = float(c.get("win") or 0)
    avg = float(c.get("avg") or 0)
    samples = int(c.get("samples") or 0)
    total = int(c.get("_total") or 0)
    rate = samples / total * 100 if total else float(c.get("useRate") or 0)
    stats_html = (
        '<div class="dcol cn"><div class="dh"><i></i>国服 · dataj<em>%s 段位</em></div>'
        '<div class="nums">'
        '<div class="n"><div class="k">前四率</div><div class="v">%.1f%%</div></div>'
        '<div class="n"><div class="k">登顶率</div><div class="v">%.1f%%</div></div>'
        '<div class="n"><div class="k">平均名次</div><div class="v">%.2f</div></div>'
        '<div class="n"><div class="k">登场率</div><div class="v">%.1f%%</div></div>'
        '</div>'
        '<div class="bar"><span style="width:%.1f%%"></span></div>'
        '<div class="k" style="font-size:10px;color:var(--ink-3);margin-top:4px">'
        '样本 %s 局</div></div>'
    ) % (c.get("tier") or "--", top4, win, avg, rate, min(100, top4), f"{samples:,}")

    # 标题右侧全部棋子
    roster = []
    for u in board:
        cls = "im c%d" % u["cost"] + (" main" if u["name"] == carry else "")
        roster.append(
            '<div class="ru"><span class="%s"><img src="%s" alt=""></span>'
            '%s<div class="nm">%s</div></div>'
            % (cls, u["img"], star_html(u.get("star"), 8), u["name"]))

    prices = [float(h.get("price") or 0) for h in c.get("heroes", []) if h.get("price")]
    avgp = sum(prices) / len(prices) if prices else 0
    play = "低费快D" if avgp and avgp <= 2.5 else ("高费运营" if avgp >= 4 else "中期成型")
    meta = "%s · 成型 %d 级 · 第 %d 位" % (play, final_lv or 9, pos + 1) if off else \
        "统计阵容 · 未匹配官方站位 · 第 %d 位" % (pos + 1)
    src_note = ('<div class="src%s">%s</div>'
                % (" warn" if auto else "", "示意站位 · 按棋子自动排布" if auto else "官方推荐站位"))

    return (
        '<article class="hc">'
        '<div class="hd"><div class="rk%s">%d</div>'
        '<div class="ttl"><div class="nm">%s</div><div class="mt">%s</div></div>'
        '%s</div>'
        '<div class="traits">%s</div>'
        '<div class="mid">'
        '<div class="boardcol">%s%s%s</div>'
        '<div class="infocol">'
        '<div class="sec">核心装备</div>%s'
        '%s%s'
        '</div></div>'
        '<div class="sec">国服表现</div>'
        '<div class="dual">%s</div>'
        '</article>'
    ) % (" t1" if pos == 0 else "", pos + 1, title, meta,
         '<div class="roster">%s</div>' % "".join(roster),
         "".join(
             '<span class="tr">%s%s<i>%d</i></span>'
             % ('<img src="%s" alt="">' % t["img"] if t["img"] else "", t["name"], t["num"])
             for t in traits),
         board_html(board, main=carry), src_note, lvl_html,
         eq_html, extra_html, aug_html, stats_html)


def build_hot(n: int = 12, per_page: int = 6) -> list[Path]:
    idx = F.Index()
    comps = build_comps(idx, n)
    if not comps:
        raise SystemExit("没有足够的统计阵容，先 python jcc.py refresh")

    cards = [comp_card(idx, c, i) for i, c in enumerate(comps)]
    pages = [cards[i:i + per_page] for i in range(0, len(cards), per_page)] or [[]]
    total = len(pages)

    head = (
        '<div class="hothead"><div>'
        '<h1>金铲铲之战 S19 热门阵容图%s</h1>'
        '<div class="sub">国服 <b>dataj 统计</b>（样本 ≥150 局，按前四率取 Top %d）　·　'
        '站位 / 装备 / 海克斯来自 <b>腾讯官方金铲铲阵容库</b>　·　'
        '羁绊按成型棋子自动计算激活档位</div></div>'
        '<div class="legend"><span><i class="cn"></i>国服统计</span></div></div>'
    )
    foot = (
        '<div class="foot">'
        '<b>数据来源</b>　国服：dataj 金铲铲 S19 阵容统计（按前四率排序，样本 ≥150 局）。'
        '站位、装备、等级节奏与海克斯：腾讯官方金铲铲阵容库。'
        '标注「示意站位」的阵容官方暂无站位数据，按棋子自动排布，仅供参考。<br>'
        '<b>口径说明</b>　前四率与登顶率为统计口径，不同分段与场次存在波动，仅供上分参考。'
        '本图仅国服数据，与云顶之弈为两套独立平衡，数值不可互套。'
        '</div>'
    )

    W = 1720
    outs = []
    for pi, page_cards in enumerate(pages, 1):
        suffix = "" if total == 1 else "（%d/%d）" % (pi, total)
        body = ('<div class="hotwrap">%s<div class="grid">%s</div>%s</div>'
                % (head % (suffix, len(comps)), "".join(page_cards), foot))
        html = ("<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'>"
                "<style>%s</style></head><body style='width:%dpx'>%s</body></html>"
                % (HOT_CSS, W, body))
        out = Path("热门阵容图_金铲铲_p%d.png" % pi)
        M.render_png(html, out, W, 2600 if total > 1 else 4200)
        print("热门阵容图:", out.resolve())
        outs.append(out)
    return outs


# ---------------------------------------------------------------- 单阵容详细图（云顶模板）

def _match_dataj(idx: F.Index, off: dict) -> dict:
    det = off["det"]
    line = det.get("line_name") or off["name"]
    tag = re.match(r"【([^】]*)】", line)
    cands = [F.norm(off["name"]), F.norm(line)]
    if tag:
        cands.append(F.norm(tag.group(1)))
        cands.append(F.norm(tag.group(1).replace("-", "")))
    for c in idx.dataj:
        cn = F.norm(c.get("name"))
        if not cn:
            continue
        for x in cands:
            if x and (cn == x or cn in x or x in cn):
                return c
    onames = {F.norm(idx.unit_name(u.get("hero_id")))
              for u in det.get("hero_location") or []}
    best, score = {}, 0.0
    for c in idx.dataj:
        names = {F.norm(h["name"]) for h in c.get("heroes", [])}
        sc = jaccard(onames, names)
        if sc > score:
            best, score = c, sc
    return best if score >= 0.5 else {}


def _detail_board(idx: F.Index, c: dict, det: dict):
    board = []
    for u in det.get("hero_location") or []:
        mm = re.match(r"(\d+)\s*,\s*(\d+)", str(u.get("location") or ""))
        if not mm:
            continue
        row, col = int(mm.group(1)) - 1, int(mm.group(2)) - 1
        if not (0 <= row < ROWS and 0 <= col < COLS):
            continue
        cid = u.get("hero_id") or ""
        row_ch = idx.unit(cid) or {}
        board.append({"name": F.norm(idx.unit_name(cid)), "img": idx.unit_icon(cid),
                      "cost": int(row_ch.get("price") or 1), "row": row, "col": col,
                      "star": 0})
    auto = False
    if not board:
        auto = True
        units = []
        for h in c.get("heroes", []):
            row_ch = idx.chess_by_name.get(F.norm(h["name"])) or {}
            units.append({"name": F.norm(h["name"]),
                          "img": row_ch.get("picture_little") or row_ch.get("picture") or "",
                          "cost": int(row_ch.get("price") or h.get("price") or 1)})
        board = auto_layout(units, c.get("carry"))
    lv3 = {str(x) for x in (det.get("level_3_heros") or "").split(",") if x}
    three = {F.norm(h["name"]) for h in c.get("heroes", []) if int(h.get("star") or 0) >= 3}
    for u in det.get("hero_location") or []:
        if str(u.get("hero_id")) in lv3:
            three.add(F.norm(idx.unit_name(u.get("hero_id"))))
    for u in board:
        u["star"] = 3 if u["name"] in three else 0
    lm = det.get("levelMap") or {}
    final_lv = max((int(k) for k, v in lm.items() if v), default=9)
    return board, auto, final_lv, three


def build_detail(kw: str, out: str = "") -> Path:
    idx = F.Index()
    off = idx.find_official(kw)
    if not off:
        raise SystemExit("官方阵容库没有「%s」，先 python jcc.py list 看阵容名" % kw)
    det = off["det"]
    c = _match_dataj(idx, off)
    board, auto, final_lv, three = _detail_board(idx, c, det)

    carry = None
    for h in c.get("heroes", []):
        if h.get("carry"):
            carry = F.norm(h["name"])
            break
    if not carry and board:
        carry = board[0]["name"]

    names = {u["name"] for u in board}
    all_traits = trait_levels(idx, names)
    traits = [t for t in all_traits if t["num"] >= 2] or all_traits[:4]

    # 标题：官方 line_name 里的羁绊顺序 + 主C（与云顶标题格式一致）
    tnames = line_traits(det)[:2]
    title = " / ".join(tnames) + (" · " + carry if carry else "")
    if not tnames:
        title = " / ".join(t["name"] for t in traits[:2]) + (" · " + carry if carry else "")

    tier = c.get("tier") or off.get("tier") or ""
    rank = 0
    if c:
        ranked = sorted([x for x in idx.dataj if (x.get("samples") or 0) >= 150],
                        key=lambda x: -(x.get("top4") or 0))
        for i, x in enumerate(ranked, 1):
            if x is c:
                rank = i
                break

    # 装备
    eq_by_hero: dict[str, list[dict]] = {}
    for e in c.get("equips") or []:
        hid = str(e.get("heroId") or "")
        hname = F.norm(idx.unit_name(hid)) if idx.unit(hid) else F.norm(idx.unit_name("1" + hid))
        erow = idx.equips.get(str(e.get("equipId"))) or {}
        if not hname or not erow:
            continue
        eq_by_hero.setdefault(hname, []).append(
            {"name": erow.get("name") or "", "img": erow.get("picture_little") or erow.get("picture") or ""})
    rows, seen = [], set()
    order = [carry] + [h["name"] for h in sorted(
        c.get("heroes", []), key=lambda h: (not h.get("sub"), not h.get("core")))]
    official_items = []
    for unit in det.get("hero_location") or []:
        name = F.norm(idx.unit_name(unit.get("hero_id")))
        items = []
        for eid in str(unit.get("equipment_id") or "").split(","):
            erow = idx.equips.get(eid) or {}
            if erow.get("name"):
                items.append({"name": erow["name"], "img": erow.get("picture_little") or ""})
        if not items or not name:
            continue
        front = str(unit.get("location") or "").split(",")[0] in {"1", "2"}
        priority = 0 if unit.get("is_carry_hero") else 1 if front else 2
        official_items.append((priority, name, items))
    for priority, name, items in sorted(official_items, key=lambda row: (row[0], -len(row[2]))):
        if name not in seen:
            role = ("主 C", "前排", "其他")[priority]
            rows.append((f"{role} {name}", items))
            seen.add(name)
    for nm in order:
        nm = F.norm(nm)
        if nm in seen or nm not in eq_by_hero:
            continue
        seen.add(nm)
        rows.append((("主 C " if nm == carry else "") + nm, eq_by_hero[nm]))
    if not rows and det.get("equipment_order"):
        items = []
        for eid in str(det["equipment_order"]).split(","):
            erow = idx.equips.get(eid) or {}
            if erow.get("name"):
                items.append({"name": erow["name"], "img": erow.get("picture_little") or ""})
        if items:
            rows.append(("优先装备", items[:6]))
    eq_html = '<div class="equips">' + "".join(
        eq_row(who, items) for who, items in rows[:3]) + "</div>"
    if not rows:
        eq_html = ('<div class="equips"><div class="eq"><span class="none">'
                   '该阵容暂无装备统计</span></div></div>')

    # 关键棋子：三星优先，不足补核心
    keys = []
    for u in board:
        if u["star"] == 3:
            keys.append('<div class="key"><img src="%s" alt=""><div><div class="kn">%s</div>'
                        '<div class="ks">需 3 星 · %s 费</div></div></div>'
                        % (u["img"], u["name"], u["cost"]))
    if len(keys) < 4:
        shown = {u["name"] for u in board if u["star"] == 3}
        for h in sorted(c.get("heroes", []),
                        key=lambda h: (not h.get("carry"), not h.get("core"), not h.get("sub"))):
            if len(keys) >= 4:
                break
            nm = F.norm(h["name"])
            if nm in shown or not (h.get("carry") or h.get("core") or h.get("sub")):
                continue
            shown.add(nm)
            row_ch = idx.chess_by_name.get(nm) or {}
            tag = "主C" if h.get("carry") else ("核心" if h.get("core") else "副C")
            keys.append('<div class="key"><img src="%s" alt=""><div><div class="kn">%s</div>'
                        '<div class="ks">%s · %s 费</div></div></div>'
                        % (row_ch.get("picture_little") or "", nm, tag, h.get("price") or "?"))
    if len(keys) < 4:
        shown = {u["name"] for u in board if u["star"] == 3}
        for u in board:
            if len(keys) >= 4:
                break
            if u["name"] in shown:
                continue
            shown.add(u["name"])
            keys.append('<div class="key"><img src="%s" alt=""><div><div class="kn">%s</div>'
                        '<div class="ks">核心 · %s 费</div></div></div>'
                        % (u["img"], u["name"], u["cost"]))
    keys_html = ""
    if keys:
        keys_html = '<div class="sec">关键棋子星级</div><div class="keys">%s</div>' % "".join(keys[:4])

    # 海克斯
    augs = []
    for hid in str((det.get("hexbuff") or {}).get("recomm") or "").split(","):
        hrow = idx.hexes.get(hid) or {}
        if hrow.get("name"):
            icon = hrow.get("picture_little") or hrow.get("icon") or ""
            augs.append('<div class="aug">%s<div><div class="an">%s</div>'
                        '<div class="aa">%s 阶</div></div></div>'
                        % ('<img src="%s" alt="">' % icon if icon else "", hrow["name"],
                           hrow.get("level") or "-"))
    aug_html = ('<div class="sec">推荐海克斯</div><div class="augs">%s</div>' % "".join(augs)) if augs else ""

    # 统计
    top4 = float(c.get("top4") or 0)
    win = float(c.get("win") or 0)
    avg = float(c.get("avg") or 0)
    samples = int(c.get("samples") or 0)
    total = 0
    try:
        total = int((F.load("dataj_comps.json") or {}).get("total_samples") or 0)
    except Exception:
        total = 0
    rate = samples / total * 100 if total else float(c.get("useRate") or 0)
    if samples > 0:
        stats = (
            '<div class="stats">'
            '<div class="sb"><div class="k">平均名次</div><div class="v">%.2f</div>'
            '<div class="d">%s 局样本</div></div>'
            '<div class="sb"><div class="k">前四率</div><div class="v">%.1f%%</div>'
            '<div class="bar"><span style="width:%.1f%%"></span></div></div>'
            '<div class="sb"><div class="k">登顶率</div><div class="v">%.1f%%</div>'
            '<div class="d">评级 %s</div></div>'
            '<div class="sb"><div class="k">登场率</div><div class="v">%.1f%%</div>'
            '<div class="d">样本 %s 局</div></div>'
            '</div>'
        ) % (avg, f"{samples:,}", top4, min(100, top4), win, tier or "--", rate, f"{samples:,}")
    else:
        stats = (
            '<div class="stats">'
            '<div class="sb"><div class="k">平均名次</div><div class="v">—</div>'
            '<div class="d">暂无统计</div></div>'
            '<div class="sb"><div class="k">前四率</div><div class="v">—</div>'
            '<div class="d">暂无统计</div></div>'
            '<div class="sb"><div class="k">登顶率</div><div class="v">—</div>'
            '<div class="d">评级 %s</div></div>'
            '<div class="sb"><div class="k">登场率</div><div class="v">—</div>'
            '<div class="d">暂无统计</div></div>'
            '</div>'
        ) % (tier or "--")

    roster = "".join(
        '<div class="u%s"><span class="im"><img src="%s" alt="%s"></span>'
        '<div class="nm">%s</div></div>'
        % (" main" if u["name"] == carry else "", u["img"], u["name"], u["name"])
        for u in board)

    chips_html = "".join(
        '<span class="tr">%s%s<i>%d</i></span>'
        % ('<img src="%s" alt="">' % t["img"] if t["img"] else "", t["name"], t["num"])
        for t in traits)

    meta = "成型 %d 级" % final_lv
    if rank:
        meta += " · 第 %d 位" % rank

    swaps = []
    for swap in det.get("hero_replace") or []:
        name = idx.unit_name(swap.get("hero_id"))
        choices = [idx.unit_name(hero_id) for hero_id in
                   str(swap.get("replace_heros") or "").split(",") if hero_id]
        if name and choices:
            swaps.append(f"{name} → {' / '.join(choices)}")
    guide = [
        ("升人口 / 搜牌", det.get("d_time")),
        ("替换位", "；".join(swaps)),
        ("开局条件", det.get("early_info")),
        ("装备优先级", det.get("equipment_info")),
        ("站位要点", det.get("location_info")),
    ]
    guide_html = "".join(
        f'<div class="sec">{label}</div><div class="guide">{escape(str(value))}</div>'
        for label, value in guide if value)

    body = (
        '<div class="sheet"><article class="card">'
        '<div class="chead"><div class="tier %s">%s</div>'
        '<div class="ttl"><div class="nm">%s</div><div class="mt">%s</div></div>'
        '<div class="roster">%s</div></div>'
        '<div class="traits">%s</div>'
        '%s'
        '<div class="sec">成型站位 <em>%s</em></div>%s'
        '<div class="sec">核心装备</div>%s'
        '%s%s%s'
        '<div class="foot">数据来源：腾讯官方金铲铲阵容库（站位 / 装备 / 海克斯）'
        '· %s · 金铲铲之战 S19</div>'
        '</article></div>'
    ) % (tier, tier or "·", title, meta, roster, chips_html, stats,
         "官方推荐站位" if not auto else "示意站位 · 按棋子自动排布",
         board_html(board, main=carry, w=46, h=53, gap=3, pad=16, labels=True),
         eq_html, keys_html, guide_html, aug_html,
         ("dataj 金铲铲 S19 阵容统计（样本 %s 局）" % f"{samples:,}") if samples
         else "dataj 暂无该阵容统计")

    html = ("<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'>"
            "<style>%s.guide{font-size:15px;line-height:1.55;padding:2px 16px 10px}"
            "</style></head><body style='width:840px'>%s</body></html>"
            % (HOT_CSS, body))
    safe = re.sub(r"[^\w\u4e00-\u9fa5]+", "_", off["name"])[:24]
    path = Path(out or ("cards_jcc/%s.png" % safe))
    path.parent.mkdir(parents=True, exist_ok=True)
    M.render_png(html, path, 840, 3600)
    title = off["name"] if off["name"].startswith("【") else f"【{off['name']}】"
    share = [f"{title} ｜ 金铲铲之战"]
    if samples:
        share.append(f"前四率 {top4:.1f}% · 登顶率 {win:.1f}% · {samples:,} 局（dataj）")
    share.extend(f"{label} {value}" for label, value in guide if value)
    code = det.get("shareCode")
    share.append(f"阵容码\n{code}" if code else "阵容码暂无官方资料")
    share_path = path.with_name(f"{path.stem}_分享文案.txt")
    share_path.write_text("\n\n".join(share) + "\n", encoding="utf-8")
    print("分享文案:", share_path.resolve())
    print("阵容图:", path.resolve())
    return path


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=12)
    args = ap.parse_args()
    build_hot(args.n)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
