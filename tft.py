#!/usr/bin/env python3
"""云顶之弈 S19 图片生成统一入口。

  python tft.py winrate              胜率榜一图流（按登顶率排序）
  python tft.py hot                  热门阵容一图流（默认 12 套）
  python tft.py hot --n 12           指定套数
  python tft.py detail 薇恩          指定阵容的详细阵容图
  python tft.py detail 摇滚恶魔 烬   多个关键词模糊匹配
  python tft.py random               随机给一套热门阵容的详细图
  python tft.py list                 列出全部可用阵容
  python tft.py refresh              重新抓取全部数据源（不重跑旧数据）
  python tft.py refresh --images     抓取后顺带重出胜率榜与热门阵容图
  python tft.py status               查看本地数据新鲜度

数据源：腾讯官方云顶主题站（国服）+ tactics.tools + lolchess.gg + Data Dragon。
"""

from __future__ import annotations

import random
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import make_card_images as M
import make_hot_comp_image as H

BASE = Path(__file__).resolve().parent


def _arg(args, name, default, cast=int):
    """安全取 --name value，缺值或非法值不抛错。"""
    if name not in args:
        return default
    i = args.index(name)
    if i + 1 >= len(args):
        print(f"警告: {name} 缺少数值，使用默认 {default}")
        return default
    try:
        return cast(args[i + 1])
    except (TypeError, ValueError):
        print(f"警告: {name} 的值 {args[i + 1]!r} 非法，使用默认 {default}")
        return default


def _comps():
    comps, raw = M.prepare()
    return comps, raw


def _foot(date):
    return ("数据来源：腾讯官方云顶之弈主题站阵容榜（国服）· 样本日期 %s。"
            "站位、装备、过渡变阵均为官方统计推荐。" % date)


# ------------------------------------------------------------------ 胜率榜

def _wilson_lower(wins, n, z=1.96):
    """Wilson 置信区间下界，避免小样本胜率虚高。"""
    if n <= 0:
        return 0.0
    p = wins / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5)
    return max(0.0, (c - m) / d)


def cmd_winrate(args):
    min_n = _arg(args, "--min", 50)
    comps, raw = _comps()
    date = raw.get("date", "")

    # 接入外服数据：tactics.tools Diamond+ 按棋子集合匹配，Jaccard ≥ 0.6 才对比
    by_id, by_key, _, _, _ = M.build_maps()
    foreign, rank = H.foreign_pool(by_id, by_key)
    for c in comps:
        c["_units"] = {u["name"] for u in c["board"]}
    H.merge(comps, foreign)
    n_fo = sum(1 for c in comps if c.get("foreign"))

    pool = [c for c in comps if c["useNum"] >= min_n]
    if not pool:
        print(f"没有样本 ≥ {min_n} 局的阵容，请调低 --min（当前最少的样本 "
              f"{min(c['useNum'] for c in comps)} 局）")
        return None
    for c in pool:
        c["_lb"] = _wilson_lower(c["win"] * c["useNum"], c["useNum"])
    ranked = sorted(pool, key=lambda c: (-c["_lb"], c["avg"]))
    top = ranked[:20]
    png = BASE / "胜率榜_S19.png"
    patch = rank["comps"]["patch"]
    total = rank["comps"]["total_games"]
    M.render_overview(
        top, png,
        "云顶之弈 S19 胜率榜 · 一图流",
        '国服 <b>腾讯官方阵容榜</b>（%s）　·　外服 <b>tactics.tools Diamond+</b>'
        '（补丁 %d，样本 %s 局）　·　按国服<b>登顶率</b>取前 <b>%d</b> 套<br>'
        '仅统计样本 ≥ <b>%d</b> 局的阵容，按 Wilson 置信下界排序以剔除小样本虚高；'
        '外服列按棋子集合匹配（≥ 60%%），<b>%d</b> 套已匹配'
        % (date, patch, f"{total:,}", len(top), min_n, n_fo),
        _foot(date), emph="win", foreign=True)
    print("胜率榜:", png)
    print("样本门槛: %d 局，入榜 %d 套，外服已匹配 %d 套" % (min_n, len(top), n_fo))
    for i, c in enumerate(top[:5]):
        f = c.get("foreign")
        fo = ("  外服 均名 %.2f 登顶 %.1f%%" % (f["avg"], f["win"] * 100)) if f else ""
        print("  %d. %-42s 登顶 %.1f%%  前四 %.1f%%  均名 %.2f  样本 %d%s"
              % (i + 1, c["name"][:40], c["win"] * 100, c["top4"] * 100,
                 c["avg"], c["useNum"], fo))
    return png


# ------------------------------------------------------------------ 热门

def cmd_hot(args):
    n = _arg(args, "--n", 12)
    if n < 1:
        print("套数必须 ≥ 1")
        return None
    return H.build_hot(n_total=n)


# ------------------------------------------------------------------ 详细图

def _match(comps, kws):
    """按关键词模糊匹配阵容名 / 主C / 羁绊。"""
    out = []
    for c in comps:
        hay = c["name"] + " " + c["carry"] + " " + " ".join(
            t["name"] for t in c["traits"])
        if all(k in hay for k in kws):
            out.append(c)
    return out


def _render_one(comps, c, date):
    """按阵容在总表中的位置出详细图。用 enumerate 定位，不依赖对象同一性。"""
    idx = next(i for i, x in enumerate(comps) if x is c)
    out = BASE / "cards" / ("%02d_%s.png" % (idx + 1, M.safe(c["name"])))
    out.parent.mkdir(parents=True, exist_ok=True)
    M.render_detail(c, idx, out, _foot(date))
    return out


def cmd_detail(args):
    kws = [a for a in args if not a.startswith("--")]
    if not kws:
        print("请给阵容名或主C，例如：python tft.py detail 薇恩")
        return None
    comps, raw = _comps()
    date = raw.get("date", "")
    hits = _match(comps, kws)
    if not hits:
        print("没找到匹配「%s」的阵容。可用阵容：" % " ".join(kws))
        for i, c in enumerate(comps):
            print("  %2d. %s" % (i + 1, c["name"]))
        return None
    # 命中多套时取登场率最高的
    hits.sort(key=lambda c: (-c["useRate"], c["avg"]))
    c = hits[0]
    out = _render_one(comps, c, date)
    print("详细阵容图:", out)
    print("  %s　均名 %.2f　前四 %.1f%%　登顶 %.1f%%　登场 %.1f%%"
          % (c["name"], c["avg"], c["top4"] * 100, c["win"] * 100, c["useRate"] * 100))
    if len(hits) > 1:
        print("  另有 %d 套匹配：%s" % (len(hits) - 1,
                                    "、".join(h["name"] for h in hits[1:5])))
    return out


# ------------------------------------------------------------------ 随机

def cmd_random(args):
    comps, raw = _comps()
    date = raw.get("date", "")
    # 从热门（登场率前 12）里随机
    hot = sorted(comps, key=lambda c: (-c["useRate"], c["avg"]))[:12]
    c = random.choice(hot)
    out = _render_one(comps, c, date)
    print("随机阵容:", c["name"])
    print("  均名 %.2f　前四 %.1f%%　登顶 %.1f%%　登场 %.1f%%"
          % (c["avg"], c["top4"] * 100, c["win"] * 100, c["useRate"] * 100))
    print("详细阵容图:", out)
    return out


# ------------------------------------------------------------------ 列表

def cmd_list(args):
    comps, _ = _comps()
    for i, c in enumerate(comps):
        print("%2d. %-46s 评级 %-2s 均名 %.2f 登顶 %.1f%% 登场 %.1f%%"
              % (i + 1, c["name"][:44], c["tier"] or "--", c["avg"],
                 c["win"] * 100, c["useRate"] * 100))
    return None


# ------------------------------------------------------------------ 刷新

FETCH_STEPS = [
    ("fetch_tft_meta.py", "腾讯官方阵容榜 + tactics.tools 页面数据"),
    ("fetch_detail.py", "腾讯官方阵容详情（站位/装备/星级/符文/变阵）"),
    ("fetch_multi_sources.py", "tactics.tools API + lolchess.gg + Data Dragon"),
]


def cmd_refresh(args):
    """依次重抓全部数据源。任一步失败即停止，不覆盖已有旧数据。"""
    limit = _arg(args, "--limit", 35)
    ok = True
    for script, desc in FETCH_STEPS:
        print(f"\n=== {desc} ({script}) ===", flush=True)
        cmd = [sys.executable, str(BASE / script)]
        if script == "fetch_detail.py":
            cmd.append(str(limit))
        r = subprocess.run(cmd, cwd=str(BASE))
        if r.returncode != 0:
            print(f"!! {script} 失败（退出码 {r.returncode}），已停止刷新，"
                  f"旧数据保持不变")
            ok = False
            break
    if not ok:
        return None
    print("\n数据刷新完成")
    if "--images" in args:
        print("\n=== 重出图片 ===")
        cmd_winrate([])
        cmd_hot(["--n", "12"])
    return True


# ------------------------------------------------------------------ 状态

def cmd_status(args):
    """看本地数据新鲜度，判断是否需要刷新。"""
    import json
    print("数据文件:")
    for f, label in [("qq_official_s19_detail.json", "官方详情"),
                     ("sources/tactics_tools.json", "tactics.tools"),
                     ("sources/lolchess_gg.json", "lolchess.gg"),
                     ("sources/ddragon_static.json", "Data Dragon")]:
        p = BASE / f
        if not p.exists():
            print(f"  {label:<16} 缺失")
            continue
        mtime = datetime.fromtimestamp(p.stat().st_mtime)
        age = datetime.now() - mtime
        flag = "  <- 建议刷新" if age > timedelta(days=1) else ""
        print(f"  {label:<16} {mtime:%Y-%m-%d %H:%M}  ({age.days} 天 {age.seconds // 3600} 小时前){flag}")
    det = BASE / "qq_official_s19_detail.json"
    if det.exists():
        d = json.loads(det.read_text(encoding="utf-8"))
        print(f"\n官方数据: 版本 {d.get('version')}  统计日期 {d.get('date')}  "
              f"阵容 {len(d.get('comps') or [])} 套")
    return None


CMDS = {"winrate": cmd_winrate, "hot": cmd_hot, "detail": cmd_detail,
        "random": cmd_random, "list": cmd_list, "refresh": cmd_refresh,
        "status": cmd_status}


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in CMDS:
        print(__doc__)
        return
    CMDS[sys.argv[1]](sys.argv[2:])


if __name__ == "__main__":
    main()
