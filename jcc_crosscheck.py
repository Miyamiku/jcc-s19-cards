#!/usr/bin/env python3
"""datatft 与 dataj 两个统计源的弈子交叉校验。

两家的口径并不相同：
  · datatft  api.datatft.com/data/explore，默认最近五天 / 铂金及以上，23.5 万局，
             按 key（DA_Yorick19 形式）给出每个弈子的对局数、前四率、登顶率、均名
  · dataj    www.dataj.cc/hero，110 个弈子，字段 top4Rate / topRate / avgPlacement

同一个弈子在两家的前四率、登顶率、均名上会存在偏差。偏差小说明两边口径接近、
结论可互相印证；偏差大则提示某一批数据跨越了版本调整，或者段位口径不一致。
这个脚本量化偏差，并把「只在一边出现」的弈子单独列出来。

产出：
  sources/jcc/crosscheck.json   逐弈子对照
  crosscheck_report.md          人读报告

用法：
  python jcc_crosscheck.py
  python jcc_crosscheck.py --md     同时刷新 markdown 报告
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
SRC = BASE / "sources" / "jcc"


def log(msg: str) -> None:
    print(msg, flush=True)


def load(name: str) -> dict:
    return json.loads((SRC / name).read_text(encoding="utf-8"))


# datatft 的 2 个特殊 key 需要手工归到正式弈子
DT_ALIAS = {
    "DA_Seraphine19_Indie": "DA_Seraphine19",   # 娑娜偶像形态，归并到本体
    "DA_19_Ahri": "DA_Ahri19",                  # key 前后缀写反
}
# datatft 的 key 拼法和官方 h5data 不一致，手工补两条
# 官方写作 DA_SeraphineIndie19（萨勒芬妮），datatft 写成 DA_Seraphine19_Indie；
# DA_19_Ahri 是前后缀写反
DT_ALIAS_NAME = {
    "DA_Seraphine19_Indie": "萨勒芬妮",
    "DA_19_Ahri": "阿狸",
}
# 同一弈子的不同中文写法，统一到 datatft 的写法
NAME_ALIAS = {
    "塔莉娅": "塔莉垭",
    # 金铲铲里阿卡丽有 K/DA 与真实伤害两个羁绊版本，dataj 分开统计，datatft 合并
    "阿卡丽(K/DA)": "阿卡丽",
    "阿卡丽(真实伤害)": "阿卡丽",
}


def weighted(items: list[tuple[dict, str]]) -> dict:
    """按样本量加权合并同名记录，避免只取到样本极少的那一条。"""
    if len(items) == 1:
        row = dict(items[0][0])
        row["_merged"] = 1
        return row

    def num(row: dict, *keys: str) -> float | None:
        for k in keys:
            v = row.get(k)
            if v is None:
                continue
            try:
                return float(v)
            except (TypeError, ValueError):
                continue
        return None

    fields = {
        "top4": ("top4", "top4Rate"),
        "won": ("won", "win"),
        "place": ("place", "avg", "avgPlacement"),
    }
    total = sum(int(row.get(key) or 0) for row, key in items)
    out: dict = {"_merged": len(items), "count": total}
    for target, cands in fields.items():
        acc = wsum = 0.0
        for row, key in items:
            w = float(row.get(key) or 0)
            v = num(row, *cands)
            if v is None:
                continue
            acc += v * w
            wsum += w
        out[target] = round(acc / wsum, 4) if wsum else None
    return out


def dt_units() -> dict[str, dict]:
    """datatft 弈子统计，key 换成中文名，同名加权合并。"""
    h5 = load("h5data.json")
    key2name = {h.get("key"): h["displayName"]
                for h in h5["heros19"] if h.get("key")}
    key2name.update(DT_ALIAS_NAME)
    buckets: dict[str, list[tuple[dict, str]]] = {}
    for u in load("datatft_explore.json")["units"]:
        name = key2name.get(u["key"])
        if name:
            buckets.setdefault(name, []).append((u, "count"))
    return {k: weighted(v) for k, v in buckets.items()}


def dj_units() -> dict[str, dict]:
    """dataj 弈子统计，同名加权合并。

    dataj 会把同一英雄拆成多条（例如娑娜有 570 / 113 / 33 / 1 局几条），
    直接按名字覆盖会取到样本仅 1 局那条，前四率 100% 之类的假值就是这么来的。
    """
    buckets: dict[str, list[tuple[dict, str]]] = {}
    for h in load("dataj_heroes.json")["heroes"]:
        name = NAME_ALIAS.get(h["name"], h["name"])
        buckets.setdefault(name, []).append((h, "samples"))
    return {k: weighted(v) for k, v in buckets.items()}


def pct(v) -> float | None:
    """dataj 落盘时已统一成百分数，这里只做数值兜底。"""
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--md", action="store_true", help="刷新 crosscheck_report.md")
    args = ap.parse_args()

    dj = dj_units()
    dt_file = SRC / "datatft_explore.json"
    if dt_file.exists():
        dt = dt_units()
    else:
        # 这个源要签名、常被 IP 限流；新机器上首次运行可能就没有。
        # 少一个对照源不该让整个命令失败，改成单源校验。
        dt = {}
        log("!! datatft 统计快照缺失（该源需签名且常限流），本次只做单源校验：dataj")
    both = sorted(set(dt) & set(dj))
    if dt:
        log(f"datatft 弈子 {len(dt)}，dataj 弈子 {len(dj)}，共有 {len(both)}")
    else:
        log(f"dataj 弈子 {len(dj)}（单源，无对照）")

    rows = []
    for name in both:
        a, b = dt[name], dj[name]
        rows.append({
            "name": name,
            "dt_top4": pct(a.get("top4")),
            "dj_top4": pct(b.get("top4")),
            "dt_win": pct(a.get("won")),
            "dj_win": pct(b.get("won")),
            "dt_place": pct(a.get("place")),
            "dj_place": pct(b.get("place")),
            "dt_count": a.get("count"),
            "dj_count": b.get("count"),
            "dt_merged": a.get("_merged", 1),
            "dj_merged": b.get("_merged", 1),
        })

    def diff(key_a: str, key_b: str) -> list[float]:
        return [abs(r[key_a] - r[key_b]) for r in rows
                if r[key_a] is not None and r[key_b] is not None]

    d_top4, d_win, d_place = diff("dt_top4", "dj_top4"), diff("dt_win", "dj_win"), diff("dt_place", "dj_place")
    stats = {
        "single_source": not dt,
        "common": len(both),
        "top4_mae": round(statistics.mean(d_top4), 2) if d_top4 else None,
        "top4_max": round(max(d_top4), 2) if d_top4 else None,
        "win_mae": round(statistics.mean(d_win), 2) if d_win else None,
        "win_max": round(max(d_win), 2) if d_win else None,
        "place_mae": round(statistics.mean(d_place), 3) if d_place else None,
        "only_dt": sorted(set(dt) - set(dj)),
        "only_dj": sorted(set(dj) - set(dt)),
    }

    if not dt:
        log("单源校验：只落 dataj 的弈子清单，偏差指标留空")
    else:
        # 偏差最大的几个，用来判断哪批数据可能跨版本
        rows.sort(key=lambda r: -(abs((r["dt_top4"] or 0) - (r["dj_top4"] or 0))))
        log(f"前四率平均偏差 {stats['top4_mae']}pp（最大 {stats['top4_max']}pp）")
        log(f"登顶率平均偏差 {stats['win_mae']}pp（最大 {stats['win_max']}pp）")
        log(f"平均名次平均偏差 {stats['place_mae']}")
        log("偏差最大的 8 个弈子：")
        for r in rows[:8]:
            log(f"  {r['name']:8} datatft {r['dt_top4']:5.1f}% / dataj {r['dj_top4']:5.1f}%"
                f"（{abs(r['dt_top4'] - r['dj_top4']):4.1f}pp）")

    if dt and (stats["only_dt"] or stats["only_dj"]):
        log(f"仅 datatft 有：{len(stats['only_dt'])} 个 {stats['only_dt'][:6]}")
        log(f"仅 dataj 有：{len(stats['only_dj'])} 个 {stats['only_dj'][:6]}")

    payload = {
        "generated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "sources": {"datatft": "api.datatft.com/data/explore", "dataj": "www.dataj.cc/hero"},
        "note": "" if dt else "datatft 快照缺失，单源校验（dataj）",
        "stats": stats,
        "rows": rows,
    }
    (SRC / "crosscheck.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"已写入 {SRC / 'crosscheck.json'}")

    if args.md:
        if not dt:
            lines = [
                "# 金铲铲 S19 弈子统计（单源）",
                "",
                f"生成时间：{payload['generated']}",
                "",
                "datatft 统计快照缺失（接口需签名、常被 IP 限流），本次只校验 dataj 单源，",
                f"共 {len(dj)} 个弈子。补齐 datatft 后重跑即可恢复双源对照：",
                "",
                "```bash",
                "python fetch_jcc.py        # 取 datatft 统计（网络未被限流时可用）",
                "python jcc.py crosscheck",
                "```",
            ]
            (BASE / "crosscheck_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
            log("已刷新 crosscheck_report.md（单源）")
            return 0
        lines = [
            "# 金铲铲 S19 双源交叉校验",
            "",
            f"生成时间：{payload['generated']}",
            "",
            "| 指标 | 前四率 | 登顶率 | 平均名次 |",
            "|---|---|---|---|",
            f"| 共有弈子 | {stats['common']} 个 | | |",
            f"| 平均偏差 | {stats['top4_mae']} pp | {stats['win_mae']} pp | {stats['place_mae']} |",
            f"| 最大偏差 | {stats['top4_max']} pp | {stats['win_max']} pp | — |",
            "",
            "## 偏差最大的 10 个弈子",
            "",
            "| 弈子 | datatft 前四率 | dataj 前四率 | 差值 |",
            "|---|---|---|---|",
        ]
        for r in rows[:10]:
            lines.append(f"| {r['name']} | {r['dt_top4']:.1f}% | {r['dj_top4']:.1f}% "
                         f"| {r['dt_top4'] - r['dj_top4']:+.1f} pp |")
        if stats["only_dt"]:
            lines += ["", "## 仅 datatft 收录", "", ", ".join(stats["only_dt"])]
        if stats["only_dj"]:
            lines += ["", "## 仅 dataj 收录", "", ", ".join(stats["only_dj"])]
        (BASE / "crosscheck_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        log("已刷新 crosscheck_report.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
