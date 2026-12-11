#!/usr/bin/env python3
"""金铲铲之战 S19 阵容数据工具 · 统一入口。

数据源（全部为国服，无外服、无需登录）：
  腾讯官方阵容库  game.gtimg.cn/.../jkzlkauto        40+ 套官方阵容（评级 / 站位 / 装备 / 海克斯 / 阵容码）
  腾讯官方资料库  game.gtimg.cn/.../jkzlk/js         棋子 / 羁绊 / 装备 / 海克斯 + 全部图标
  dataj          www.dataj.cc                        阵容与弈子统计（主统计源，带真实样本量）
  datatft        jcc.datatft.com                     弈子 / 羁绊 / 装备统计（第二统计源，23.5 万局）
  jccvvvip       jccvvvip.com                        阵容码与打法（统计为 dataj 二次整理，不作口径）

命令：
  python jcc.py winrate [--min 150]   生成胜率榜一图流
  python jcc.py crosscheck            两源弈子统计交叉校验
  python jcc.py list                  列出已入库阵容
  python jcc.py refresh               抓取全部数据源（含校验）
  python jcc.py status                查看各源数据时间与规模
  python jcc.py compare               云顶 vs 金铲铲 棋子属性差异
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
SRC = BASE / "sources" / "jcc"

# (脚本, 说明, 是否可跳过失败)
FETCHERS = [
    ("fetch_jcc.py", "腾讯官方阵容库 + 资料库", False),
    ("fetch_dataj.py", "dataj 阵容榜 + 弈子统计", False),
    ("fetch_h5data.py", "datatft 静态包（弈子字典）", True),
    ("fetch_vvvip.py", "jccvvvip 阵容码与打法", True),
]


def log(msg: str) -> None:
    print(msg, flush=True)


def run(script: str, *args: str) -> int:
    """在当前目录下跑一个脚本，透传输出。"""
    cmd = [sys.executable, str(BASE / script), *args]
    return subprocess.call(cmd, cwd=str(BASE))


def load(name: str) -> dict | None:
    p = SRC / name
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


# ---------------------------------------------------------------- 命令

def cmd_doctor(args: argparse.Namespace) -> int:
    return run("doctor.py")


def cmd_winrate(args: argparse.Namespace) -> int:
    argv = ["make_jcc_winrate.py", "--min", str(args.min), "--top", str(args.top),
            "--metric", args.metric]
    if args.out:
        argv += ["--out", args.out]
    return run(*argv)


def cmd_crosscheck(args: argparse.Namespace) -> int:
    return run("jcc_crosscheck.py", "--md")


def cmd_compare(args: argparse.Namespace) -> int:
    return run("jcc_compare.py", "--json")


def cmd_list(args: argparse.Namespace) -> int:
    dj = load("dataj_comps.json")
    comps = (dj or {}).get("comps") or []
    if not comps:
        log("没有阵容数据，先运行：python jcc.py refresh")
        return 1

    vv = {(c.get("name") or ""): c for c in (load("vvvip_comps.json") or {}).get("comps", [])}
    rows = sorted(comps, key=lambda c: -(c.get("top4") or 0))
    log(f"共 {len(rows)} 套（dataj 统计口径）\n")
    log(f"{'#':>3}  {'阵容':22} {'前四率':>7} {'登顶率':>7} {'均名':>6} "
        f"{'样本':>7}  {'羁绊'}")
    for i, c in enumerate(rows, 1):
        name = (c.get("name") or "").strip()[:22]
        traits = "/".join((c.get("traits") or [])[:4])
        log(f"{i:>3}  {name:24} {c.get('top4') or 0:>6.1f}% {c.get('win') or 0:>6.1f}% "
            f"{c.get('avg') or 0:>6.2f} {c.get('samples') or 0:>7,}  {traits}")
    if vv:
        log(f"\n另有 jccvvvip 收录 {len(vv)} 套（含阵容码 {sum(1 for v in vv.values() if v.get('code'))} 套）")
    return 0


def cmd_refresh(args: argparse.Namespace) -> int:
    log(f"开始抓取 · {datetime.now():%Y-%m-%d %H:%M:%S}")
    failed = []
    for script, desc, optional in FETCHERS:
        log(f"\n=== {desc}（{script}）===")
        code = run(script)
        if code != 0:
            if optional:
                log(f"  {desc} 失败（可选源，继续）")
            else:
                log(f"  {desc} 失败")
                failed.append(desc)
    log("\n=== 双源交叉校验 ===")
    if run("jcc_crosscheck.py", "--md") != 0:
        failed.append("双源校验")

    if args.images:
        log("\n=== 出图 ===")
        if run("make_jcc_winrate.py", "--min", str(args.min)) != 0:
            failed.append("出图")

    log("")
    if failed:
        log(f"完成，但有 {len(failed)} 个必需源失败：{'、'.join(failed)}")
        return 1
    log("全部完成")
    return 0


# 缺文件时不要笼统写「缺失」：注明是没抓过、还是这条源本身接不通
MISSING = {
    "datatft 静态包": "缺失（运行 python fetch_h5data.py 补齐）",
}


def _fmt_h5(d: dict) -> str:
    """静态包的键名带赛季号，按前缀取，换季不会静默变 0。"""
    import fetch_h5data
    heroes, hk = fetch_h5data.pick(d, "heros")
    races, rk = fetch_h5data.pick(d, "races")
    if not heroes:
        return f"结构异常（无 heros* 键，现有 {', '.join(list(d)[:5])}）"
    return f"{len(heroes)} 弈子 / {len(races)} 种族（{hk} / {rk}）"


def _fmt_crosscheck(d: dict) -> str:
    st = d.get("stats") or {}
    if st.get("single_source"):
        return "单源（dataj），datatft 快照缺失"
    return (f"共有 {st.get('common')} 弈子 · "
            f"前四率平均偏差 {st.get('top4_mae')}pp")


def _uniq(data: dict | list | None) -> int:
    """资料库按星级 / 档位存多条，统计去重后的条目数。

    官方资料库用 name 标识，datatft 统计用 key（同一羁绊有 1/2/3 档多行）。
    """
    rows = list(data.values()) if isinstance(data, dict) else list(data or [])
    return len({(r or {}).get("name") or (r or {}).get("key") for r in rows
                if (r or {}).get("name") or (r or {}).get("key")})


def cmd_info(args: argparse.Namespace) -> int:
    return run("jcc_features.py", "info", args.kw)


def cmd_guide(args: argparse.Namespace) -> int:
    return run("jcc_features.py", "guide", args.kw)


def cmd_detail(args: argparse.Namespace) -> int:
    argv = ["jcc_features.py", "detail", args.kw]
    if args.out:
        argv += ["--out", args.out]
    return run(*argv)


def cmd_hot(args: argparse.Namespace) -> int:
    return run("jcc_features.py", "hot", "--n", str(args.n))


def cmd_random(args: argparse.Namespace) -> int:
    return run("jcc_features.py", "random")


def cmd_status(args: argparse.Namespace) -> int:
    meta = load("meta.json") or {}
    official = meta.get("season_official")
    note = f"（金铲铲配置原文 {official}，与云顶差一位编号）" if official and official != meta.get("season") else ""
    log(f"版本：{meta.get('season', '?')} {meta.get('season_name', '')} "
        f"v{meta.get('version', '?')}（mode {meta.get('mode', '?')}）{note}")
    if meta.get("fetched"):
        log(f"官方资料抓取于 {meta['fetched']}")

    log("\n【数据源状态】")
    checks = [
        ("腾讯官方阵容库", "lineup.json", lambda d: f"{len(d.get('lineup_list') or [])} 套"),
        ("腾讯官方资料库", "chess.js",
         lambda d: f"{_uniq(d.get('data'))} 个棋子（{len(d.get('data') or {})} 条含星级）"),
        ("腾讯官方羁绊", "trait.js",
         lambda d: f"{_uniq(d.get('data'))} 个羁绊（{len(d.get('data') or {})} 条含档位）"),
        ("dataj 阵容", "dataj_comps.json",
         lambda d: f"{len(d.get('comps') or [])} 套 · 样本 {sum(c.get('samples') or 0 for c in d.get('comps') or []):,}"),
        ("dataj 弈子", "dataj_heroes.json", lambda d: f"{len(d.get('heroes') or [])} 个"),
        ("datatft 统计", "datatft_explore.json",
         lambda d: f"{len(d.get('units') or [])} 弈子 / {_uniq(d.get('traits'))} 羁绊 / "
                   f"{len(d.get('equips') or [])} 装备 · {(d.get('base') or {}).get('count', 0):,} 局"),
        ("datatft 静态包", "h5data.json", _fmt_h5),
        ("jccvvvip 阵容码", "vvvip_comps.json",
         lambda d: f"{len(d.get('comps') or [])} 套 · 含码 {d.get('with_code', 0)} 套"),
        ("双源校验", "crosscheck.json", _fmt_crosscheck),
    ]
    for label, filename, fmt in checks:
        d = load(filename)
        if d is None:
            note = MISSING.get(label, "缺失")
            log(f"  {label:14} {note}")
            continue
        try:
            detail = fmt(d)
        except (AttributeError, TypeError):
            detail = "结构异常"
        stamp = (d.get("fetched") or d.get("_fetched") or d.get("_fetchedAt")
                 or d.get("generated") or "")
        if label == "datatft 统计" and meta.get("stats_fresh") is False:
            detail += "（沿用快照，接口被拒）"
        if not stamp:
            # 快照可能来自旧版本、没有时间字段；用文件修改时间兜底，
            # 至少能看出这份数据有多旧（datatft 常沿用旧快照）
            f = SRC / filename
            if f.exists():
                stamp = datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
        log(f"  {label:14} {detail}" + (f"  ({stamp})" if stamp else ""))

    out = BASE / "金铲铲胜率榜_S19.png"
    if out.exists():
        mtime = datetime.fromtimestamp(out.stat().st_mtime)
        log(f"\n胜率榜图片：{out.name}（{mtime:%m-%d %H:%M}，{out.stat().st_size // 1024} KB）")
    else:
        log("\n胜率榜图片：尚未生成，运行 python jcc.py winrate")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="金铲铲之战 S19 阵容数据工具")
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("winrate", help="生成胜率榜一图流")
    p.add_argument("--min", type=int, default=150, help="样本门槛（默认 150）")
    p.add_argument("--top", type=int, default=30, help="最多上榜几套（默认 30）")
    p.add_argument("--out", default="", help="输出文件名（默认 金铲铲胜率榜_S19.png）")
    p.add_argument("--metric", choices=("win", "top4", "both"), default="win",
                   help="登顶榜、稳定上分榜，或同时生成两张")
    p.set_defaults(func=cmd_winrate)

    sub.add_parser("doctor", help="连通性自检（换机器先跑这个）").set_defaults(func=cmd_doctor)
    sub.add_parser("crosscheck", help="两源弈子统计交叉校验").set_defaults(func=cmd_crosscheck)
    sub.add_parser("compare", help="云顶 vs 金铲铲 属性差异").set_defaults(func=cmd_compare)
    sub.add_parser("list", help="列出已入库阵容").set_defaults(func=cmd_list)

    p = sub.add_parser("info", help="棋子/羁绊/装备/海克斯 效果查询")
    p.add_argument("kw", help="名字，如 阿狸 / 心之钢 / 珠光护手")
    p.set_defaults(func=cmd_info)

    p = sub.add_parser("guide", help="阵容攻略（组成/装备/海克斯/节奏/站位）")
    p.add_argument("kw", help="阵容关键词，如 金克丝")
    p.set_defaults(func=cmd_guide)

    p = sub.add_parser("detail", help="单阵容详细图")
    p.add_argument("kw", help="阵容关键词")
    p.add_argument("--out", default="", help="输出文件名")
    p.set_defaults(func=cmd_detail)

    p = sub.add_parser("hot", help="热门阵容图（每张 6 套，分页）")
    p.add_argument("--n", type=int, default=12, help="总共取几套（默认 12，即 2 张）")
    p.set_defaults(func=cmd_hot)

    sub.add_parser("random", help="随机一套热门阵容详细图").set_defaults(func=cmd_random)
    sub.add_parser("status", help="查看数据源状态").set_defaults(func=cmd_status)

    p = sub.add_parser("refresh", help="抓取全部数据源")
    p.add_argument("--images", action="store_true", help="顺便出图")
    p.add_argument("--min", type=int, default=150, help="出图时的样本门槛")
    p.set_defaults(func=cmd_refresh)

    args = ap.parse_args()
    if not getattr(args, "func", None):
        ap.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
