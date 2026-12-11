"""赛季编号换算：金铲铲配置里的赛季号比云顶（客户端）版本号大 1。

同一套内容、两套编号，项目对外标签一律跟版本号走。
核对依据（2026-12-11，官方 versiondataconfig.js + 云顶 chess.js）：

  云顶 chess.js 头 2026.S19 / 16.24（2026-12-09 更新）棋子表 101 个，
    与金铲铲配置 S20「棱彩音乐盛典」(19.19.2 / mode 19) 重合 91 个；
    与金铲铲配置 S19「英雄联盟传奇」(18.18.8 / mode 16) 只重合 61 个。
  两套差异集中在乐器与偶像单位的本地化名（尤克里里/小提琴、炼狱偶像/地狱偶像），
  属同一套内容的不同命名 —— 即 云顶 S19 == 金铲铲配置 S20。

所以：展示层用 display_season() 换算成 S19；原始赛季号另存 season_official 备查，
抓取用的 URL（m{数字} 阵容库、{版本}-{赛季} 资料库目录）仍必须用配置原文。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

# 配置赛季号 - 对外赛季号
OFFICIAL_OFFSET = 1

# meta.json 读不到时的兜底，与 sources/jcc/meta.json 保持一致
FALLBACK_SEASON = "S19"


def current_season(meta_path: str | Path) -> str:
    """读取 meta.json 的对外赛季号，读不到就用兜底值。"""
    try:
        meta = json.loads(Path(meta_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return FALLBACK_SEASON
    return str(meta.get("season") or FALLBACK_SEASON)


def display_season(official: str | None) -> str:
    """配置里的赛季号 -> 对外展示的赛季号（云顶编号）。"""
    text = str(official or "").strip()
    m = re.fullmatch(r"S(\d+)", text)
    if not m:
        return text or "?"
    n = int(m.group(1))
    if n <= OFFICIAL_OFFSET:          # S1 时空裂痕为金铲铲独有赛季，不换算
        return f"S{n}"
    return f"S{n - OFFICIAL_OFFSET}"


def official_season(display: str | None) -> str:
    """对外展示的赛季号 -> 配置里的赛季号（用不到时不必调用）。"""
    text = str(display or "").strip()
    m = re.fullmatch(r"S(\d+)", text)
    if not m:
        return text or "?"
    n = int(m.group(1))
    return f"S{n + OFFICIAL_OFFSET}"
