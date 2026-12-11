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
import re
import sys
from datetime import datetime
from pathlib import Path

from jcc_season import display_season

BASE = Path(__file__).resolve().parent
JCC = BASE / "sources" / "jcc"

# 同一棋子在两站的写法差异（金铲铲写法 -> 云顶写法）
ALIAS = {
    "塔莉娅": "塔莉垭",
    "烈娜塔戈拉斯克": "烈娜塔·戈拉斯克",
}

# 同一棋子被拆成多个形态时，用括号里的标记对齐云顶的种族 ID 片段
VARIANT_HINT = [
    ("k/da", "KDA19"),
    ("kda", "KDA19"),
    ("真实伤害", "TrueDamage19"),
]

# 云顶 chess.js 的赛季字段形如 "2026.S19"，金铲铲配置写 "S20"：
# 两边归一成云顶编号再比，归一后不一致说明内容不是同一套，不做数值对比
def _season_of(raw: str | None, mobile: bool = False) -> str:
    text = str(raw or "")
    m = re.search(r"S\d+", text)
    token = m.group(0) if m else text.strip()
    return display_season(token) if mobile else token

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
    """官方阵容库里实际使用的棋子 ID（正式棋子的判定依据之一）。"""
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


def _norm(name: str) -> str:
    """归一化名字：并掉两站写法差异，再去掉间隔号、空格与括号里的形态标记。"""
    s = ALIAS.get((name or "").strip(), (name or "").strip())
    s = re.sub(r"[·・\s]", "", s)
    s = re.sub(r"\(.*?\)|（.*?）", "", s)
    return s


def _variant(name: str) -> str:
    """取括号里的形态标记，例如「阿卡丽(K/DA)」-> KDA19。"""
    m = re.search(r"\((.*?)\)|（(.*?)）", name or "")
    tag = ((m.group(1) or m.group(2) or "") if m else "").strip().lower()
    for hint, race in VARIANT_HINT:
        if hint in tag:
            return race
    return ""


def _pc_variant(row: dict) -> str:
    """云顶用 raceIds 区分形态，取对应的种族片段作为形态键。"""
    ids = ",".join(str(row.get(k) or "") for k in ("raceIds", "jobIds", "synergies"))
    for _, race in VARIANT_HINT:
        if race in ids:
            return race
    return ""


def _real_pc(row: dict) -> bool:
    """云顶侧只留能上场的正式棋子：0 费的是召唤物 / 特殊单位。"""
    return (_num(row.get("price")) or 0) > 0 and bool((row.get("displayName") or "").strip())


def _real_jcc(row: dict) -> bool:
    """金铲铲侧同：species / class 为 -1 或空说明是召唤物、乐器等特殊单位。"""
    sp = str(row.get("species") or "").strip()
    cl = str(row.get("class") or "").strip()
    return sp not in ("", "-1") or cl not in ("", "-1")


def _label(key: tuple[str, str], row: dict) -> str:
    """展示名：名字带上形态后缀，避免两行同名看不出区别。"""
    name = (row.get("displayName") or row.get("name") or key[0]).strip()
    if not key[1]:
        return name
    suffix = "K/DA" if key[1] == "KDA19" else "真实伤害"
    return f"{name}({suffix})"


def load_sides() -> tuple[dict, dict, dict]:
    """返回 (云顶棋子表, 金铲铲棋子表, 版本信息)，键为 (归一化名, 形态)。

    金铲铲把同一棋子拆成「阿卡丽(K/DA)」「阿卡丽(真实伤害)」两条，云顶用 raceIds
    区分，所以必须带上形态才能一一对上，否则会把变体算成「仅一侧有」。
    金铲铲 chess.js 按星级存多条（11550 / 21550 / 31550 / 41550），只取 1 星基准值。
    """
    pc_raw = _load(BASE / "chess.js")
    jc_raw = _load(JCC / "chess.js")

    pc_rows: dict[str, list[dict]] = {}
    for row in pc_raw["data"]:
        if _real_pc(row):
            pc_rows.setdefault(_norm(row["displayName"]), []).append(row)

    pc: dict[tuple[str, str], dict] = {}
    for name, rows in pc_rows.items():
        # 只有同名被拆成多条时才用 raceIds 判形态；否则 raceIds 里那个
        # 真实伤害/KDA 只是棋子所属羁绊，不是形态标记
        for row in rows:
            key = (name, _pc_variant(row) if len(rows) > 1 else "")
            pc.setdefault(key, row)

    official_ids = _lineup_hero_ids()
    candidates: dict[tuple[str, str], list[tuple[int, dict]]] = {}
    for cid, row in (jc_raw.get("data") or {}).items():
        cid = str(cid)
        if not cid.startswith("1"):       # 只保留 1 星条目
            continue
        name = (row.get("name") or "").strip()
        if not name or not _real_jcc(row):
            continue
        # 排序优先级：阵容库正式 ID > ID 更小
        rank = 0 if cid in official_ids else 1
        candidates.setdefault((_norm(name), _variant(name)), []).append((rank, row))

    jc: dict[tuple[str, str], dict] = {}
    for key, items in candidates.items():
        items.sort(key=lambda x: (x[0], str(x[1].get("id"))))
        jc[key] = items[0][1]

    pc_season = str(pc_raw.get("season") or "")
    jc_season = str(jc_raw.get("season") or "")
    ver = {
        "pc_version": pc_raw.get("version"),
        "pc_season": pc_season,
        "pc_time": pc_raw.get("time"),
        "jcc_version": jc_raw.get("version"),
        "jcc_season": jc_season,
        "jcc_time": jc_raw.get("time"),
        # 云顶赛季编号比金铲铲配置少一位，归一后相同才是同一套内容
        "season_pair": f"{_season_of(pc_season)} ↔ {_season_of(jc_season, mobile=True)}",
        "season_matched": _season_of(pc_season) == _season_of(jc_season, mobile=True),
    }
    return pc, jc, ver


def version_in_sync(ver: dict) -> bool:
    """赛季内容一致、且金铲铲数据不早于云顶数据 -> 视为版本同步，允许对比。"""
    def parse(s: str | None):
        if not s:
            return None
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                return datetime.strptime(str(s).strip(), fmt)
            except ValueError:
                continue
        return None

    if ver.get("season_pair") and not ver.get("season_matched"):
        return False                    # 赛季都对不上，比数值没有意义
    a, b = parse(ver.get("pc_time")), parse(ver.get("jcc_time"))
    if not a or not b:
        return True                     # 缺时间信息时按同步处理
    return b >= a.replace(hour=0, minute=0, second=0)


def compare(eps_speed: float = 0.001) -> dict:
    pc, jc, ver = load_sides()
    sync = version_in_sync(ver)

    matched = sorted(set(pc) & set(jc), key=lambda k: _label(k, pc[k]))
    rows = []
    diff_names = []
    for key in matched:
        p, j = pc[key], jc[key]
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
            # 无蓝条棋子的写法不一致：云顶写 4/4，金铲铲写 0/0，属同一含义
            if (not same and label in ("初始法力", "法力上限")
                    and min(pv, jv) == 0 and max(pv, jv) <= 4):
                same = True
            if not same:
                changed = True
            fields.append({
                "label": label,
                "pc": int(pv) if as_int else round(pv, 2),
                "jcc": int(jv) if as_int else round(jv, 2),
                "diff": (round(jv - pv, 2) if not as_int else int(jv - pv)),
                "same": same,
            })
        name = _label(key, p)
        if changed:
            diff_names.append(name)
        rows.append({"name": name, "changed": changed, "fields": fields})

    pc_only = sorted((_label(k, v) for k, v in pc.items() if k not in jc))
    jc_only = sorted((_label(k, v) for k, v in jc.items() if k not in pc))

    return {
        "version": ver,
        "in_sync": sync,
        "matched": len(matched),
        "pc_only": pc_only,
        "jcc_only": jc_only,
        "diff_count": len(diff_names),
        "rows": rows,
    }


def main() -> None:
    res = compare()
    v = res["version"]
    print(f"云顶   {v['pc_version']} / {v['pc_season']} / 数据 {v['pc_time']}")
    raw = str(v["jcc_season"])
    label = display_season(raw)
    note = f"（配置原文 {raw}）" if label != raw else ""
    print(f"金铲铲 {v['jcc_version']} / {label}{note} / 数据 {v['jcc_time']}")
    pair = ("同一赛季（云顶编号少一位）" if v.get("season_matched")
            else "赛季对不上，需先确认映射")
    print(f"赛季对应：{v.get('season_pair')} → {pair}")
    print(f"版本同步：{'是，允许对比' if res['in_sync'] else '否，不做数值对比'}")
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
        # 与其它产物放同一目录，根目录不再散落 JSON
        out = JCC / "comp_diff.json"
        out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\n已写出 {out}")


if __name__ == "__main__":
    main()
