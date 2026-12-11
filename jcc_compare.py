#!/usr/bin/env python3
"""对比云顶之弈与金铲铲之战的棋子属性差异。

规则（用户约定）：
1. 版本同步（金铲铲数据不比云顶旧）且数值有差异 -> 出对比图，标出差异项
2. 版本同步且数值完全一致 -> 沿用现有云顶图，不额外标注金铲铲
3. 金铲铲版本落后云顶（数据快照更旧）-> 不做数值对比，直接用云顶官方图

用法：
  python jcc_compare.py            打印差异摘要
  python jcc_compare.py --json     输出 comp_diff.json
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
JCC = BASE / "sources" / "jcc"

# (展示名, 云顶字段, 金铲铲字段, 是否取整)
FIELDS = [
    ("生命", "life", "initHP", True),
    ("攻击", "attack", "initAttackDamage", True),
    ("护甲", "armor", "armor", True),
    ("魔抗", "spellBlock", "magicResist", True),
    ("攻速", "attackSpeed", "attackSpeed", False),
    ("射程", "attackRange", "attackRange", True),
    ("初始法力", "startMagic", "initMP", True),
    ("法力上限", "magic", "maxMP", True),
]


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _num(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _same(a: float, b: float, eps: float) -> bool:
    return abs(a - b) <= eps


def _lineup_hero_ids() -> set[str]:
    """官方阵容库里实际使用的棋子 ID（作为正式 ID 的判定依据）。"""
    path = JCC / "lineup.json"
    if not path.exists():
        return set()
    ids: set[str] = set()
    try:
        data = _load(path)
    except Exception:                    # noqa: BLE001
        return set()
    for comp in data.get("lineup_list") or []:
        try:
            det = json.loads(comp.get("detail") or "{}")
        except json.JSONDecodeError:
            continue
        for slot in det.get("hero_location") or []:
            if slot.get("hero_id"):
                ids.add(str(slot["hero_id"]))
    return ids


def load_sides() -> tuple[dict, dict, dict]:
    """返回 (云顶棋子表, 金铲铲棋子表, 版本信息)。

    金铲铲 chess.js 按星级存多条（1星 11550 / 2星 21550 / 3星 31550 / 4星 41550），
    只取 1 星基准值；同名的变身形态用阵容库里出现的正式 ID 优先。
    """
    pc_raw = _load(BASE / "chess.js")
    jc_raw = _load(JCC / "chess.js")

    pc = {}
    for row in pc_raw["data"]:
        name = (row.get("displayName") or "").strip()
        if name:
            pc[name] = row

    official_ids = _lineup_hero_ids()
    candidates: dict[str, list[tuple[int, dict]]] = {}
    for cid, row in (jc_raw.get("data") or {}).items():
        cid = str(cid)
        if not cid.startswith("1"):       # 只保留 1 星条目
            continue
        name = (row.get("name") or "").strip()
        if not name:
            continue
        # 排序优先级：阵容库正式 ID > 价位/技能更完整 > ID 更小
        rank = 0 if cid in official_ids else 1
        candidates.setdefault(name, []).append((rank, row))

    jc = {}
    for name, items in candidates.items():
        items.sort(key=lambda x: (x[0], str(x[1].get("id"))))
        jc[name] = items[0][1]

    ver = {
        "pc_version": pc_raw.get("version"),
        "pc_season": pc_raw.get("season"),
        "pc_time": pc_raw.get("time"),
        "jcc_version": jc_raw.get("version"),
        "jcc_season": jc_raw.get("season"),
        "jcc_time": jc_raw.get("time"),
    }
    return pc, jc, ver


def version_in_sync(ver: dict) -> bool:
    """金铲铲数据不早于云顶数据 -> 视为版本同步，允许对比。"""
    def parse(s: str | None):
        if not s:
            return None
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                return datetime.strptime(str(s).strip(), fmt)
            except ValueError:
                continue
        return None

    a, b = parse(ver.get("pc_time")), parse(ver.get("jcc_time"))
    if not a or not b:
        return True                     # 缺时间信息时按同步处理
    return b >= a.replace(hour=0, minute=0, second=0)


def compare(eps_speed: float = 0.001) -> dict:
    pc, jc, ver = load_sides()
    sync = version_in_sync(ver)

    matched = sorted(set(pc) & set(jc))
    rows = []
    diff_names = []
    for name in matched:
        p, j = pc[name], jc[name]
        fields = []
        changed = False
        for label, pk, jk, as_int in FIELDS:
            pv, jv = _num(p.get(pk)), _num(j.get(jk))
            if pv is None or jv is None:
                continue
            # 云顶侧为 0 而金铲铲有值，通常是云顶数据缺失（如召唤物），不算差异
            if pv <= 0 < jv and label != "初始法力":
                continue
            eps = eps_speed if label == "攻速" else 0.5
            same = _same(pv, jv, eps)
            if not same:
                changed = True
            fields.append({
                "label": label,
                "pc": int(pv) if as_int else round(pv, 2),
                "jcc": int(jv) if as_int else round(jv, 2),
                "diff": (round(jv - pv, 2) if not as_int else int(jv - pv)),
                "same": same,
            })
        if changed:
            diff_names.append(name)
        rows.append({"name": name, "changed": changed, "fields": fields})

    return {
        "version": ver,
        "in_sync": sync,
        "matched": len(matched),
        "pc_only": sorted(set(pc) - set(jc)),
        "jcc_only": sorted(set(jc) - set(pc)),
        "diff_count": len(diff_names),
        "rows": rows,
    }


def main() -> None:
    res = compare()
    v = res["version"]
    print(f"云顶   {v['pc_version']} / {v['pc_season']} / 数据 {v['pc_time']}")
    print(f"金铲铲 {v['jcc_version']} / {v['jcc_season']} / 数据 {v['jcc_time']}")
    print(f"版本同步：{'是，允许对比' if res['in_sync'] else '否，金铲铲落后，不做对比'}")
    print(f"同名棋子 {res['matched']} 个，属性有差异 {res['diff_count']} 个")
    if res["pc_only"]:
        print(f"仅云顶有：{len(res['pc_only'])} 个 {res['pc_only'][:8]}")
    if res["jcc_only"]:
        print(f"仅金铲铲有：{len(res['jcc_only'])} 个 {res['jcc_only'][:8]}")

    shown = [r for r in res["rows"] if r["changed"]][:12]
    if shown:
        print("\n差异样例：")
        for r in shown:
            parts = []
            for f in r["fields"]:
                if f["same"]:
                    continue
                if isinstance(f["pc"], float):
                    parts.append(f"{f['label']} {f['pc']}→{f['jcc']}")
                else:
                    parts.append(f"{f['label']} {f['pc']}→{f['jcc']}({f['diff']:+d})")
            print(f"  {r['name']:<8} " + "  ".join(parts))

    if "--json" in sys.argv:
        out = BASE / "comp_diff.json"
        out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\n已写出 {out}")


if __name__ == "__main__":
    main()
