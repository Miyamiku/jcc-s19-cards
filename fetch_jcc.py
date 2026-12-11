#!/usr/bin/env python3
"""抓取金铲铲之战（国服）数据。

数据源（全部国服，无外服）：
1. 腾讯官方阵容库  jkzlkauto —— 官方编辑精选阵容，含评级、站位、装备、海克斯、运营思路
2. 腾讯官方资料库  jkzlk/js   —— 棋子/羁绊/装备/海克斯/任务静态数据（含攻防属性）
3. datatft 金铲铲  api.datatft.com —— 弈子/羁绊/装备的真实对局统计（登场率、前四率、登顶率）

版本号从 versiondataconfig.js 读取，赛季/模式变化时自动跟随。

用法：
  python fetch_jcc.py           抓取全部数据源
  python fetch_jcc.py --check   只看当前版本，不抓取
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

import netutil
from datatft import SourceUnavailable, fetch_explore
from jcc_season import display_season

BASE = Path(__file__).resolve().parent
OUT = BASE / "sources" / "jcc"

CDN = "https://game.gtimg.cn/images/lol/act/jkzlk"
VERSION_CONF = f"{CDN}/js/config/versiondataconfig.js"
LINEUP_TPL = ("https://game.gtimg.cn/images/lol/act/jkzlkauto/json/lineupJson/"
              "m{mode}/{channel}/{season}/lineup_detail_total.json")

# 官方阵容库地址规则里的固定值：金铲铲当前渠道 11
CHANNEL = "11"

HEADERS = {"Referer": "https://jcc.qq.com/"}


def log(msg: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def get(url: str, retries: int = netutil.RETRIES) -> str:
    """官方 CDN 取文本，重试与限速统一走 netutil。"""
    return netutil.http_get(url, HEADERS, retries=retries)


# ---------------------------------------------------------------- 版本解析

def _vkey(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v) or [0])


def resolve_version() -> dict:
    """从 versiondataconfig.js 解析当前赛季。

    该文件是所有赛季的数组，每条含 is_newest_version 标记和各自的资料库路径
    （herourl / traiturl / equipurl / hexurl ...）。取版本号最大的最新赛季。
    """
    text = get(VERSION_CONF)
    rows = json.loads(text)
    if not isinstance(rows, list):
        raise RuntimeError("versiondataconfig.js 结构异常，预期为数组")

    newest = [r for r in rows if str(r.get("is_newest_version")) == "1"]
    if not newest:
        raise RuntimeError("versiondataconfig.js 里没有 is_newest_version=1 的条目")
    conf = max(newest, key=lambda r: _vkey(str(r.get("version", "0"))))

    mode = str(conf.get("mode") or "19")
    official = str(conf.get("season") or "S20")
    season = display_season(official)          # 对外标签，跟云顶版本号走
    ver = str(conf.get("version") or "")
    # 资料库目录直接用配置里的 herourl，例如 /19/19.19.2-S20/chess.js
    hero_url = str(conf.get("herourl") or "")
    lib = (f"{CDN}/js{hero_url.rsplit('/', 1)[0]}" if hero_url
           else f"{CDN}/js/{mode}/{ver}-{official}")
    # 阵容库：m{配置赛季数字}/{渠道}/{mode}，这里必须用配置原文
    season_num = official[1:] if official.startswith("S") else official
    return {
        "version": ver,
        "season": season,
        "season_official": official,
        "mode": mode,
        "name": conf.get("name"),
        "lib": lib,
        "lineup": LINEUP_TPL.format(mode=season_num, channel=CHANNEL, season=mode),
        "raw": conf,
    }


# ---------------------------------------------------------------- 抓取

STATIC_FILES = ["chess", "trait", "equip", "hex", "mission"]
# 注：goop.js / card.js 本季是空壳（data 为空），抓了也只是两个 0 条目的文件，
# 已从列表移除；将来官方填了内容再加回来。


def fetch_official(ver: dict) -> dict:
    result = {}

    log(f"官方阵容库 {ver['lineup']}")
    text = get(ver["lineup"])
    lineup = json.loads(text)
    lineup["_source"] = ver["lineup"]
    lineup["_fetched"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    (OUT / "lineup.json").write_text(
        json.dumps(lineup, ensure_ascii=False, indent=1), encoding="utf-8")
    n = len(lineup.get("lineup_list") or [])
    log(f"  阵容 {n} 套，官方更新时间 {lineup.get('time')}")

    for name in STATIC_FILES:
        url = f"{ver['lib']}/{name}.js"
        try:
            text = get(url)
        except RuntimeError as exc:
            log(f"  跳过 {name}: {exc}")
            continue
        (OUT / f"{name}.js").write_text(text, encoding="utf-8")
        try:
            obj = json.loads(text)
            size = len(obj.get("data") or {})
        except json.JSONDecodeError:
            size = "?"
        log(f"  {name}.js  条目 {size}")
        result[name] = url

    return result


def fetch_datatft() -> dict:
    """datatft 统计。取不到就抛 SourceUnavailable，绝不写入空壳覆盖旧快照。"""
    log("datatft 统计（api.datatft.com/data/explore）")
    out = fetch_explore()
    units = out.get("units") or []
    (OUT / "datatft_explore.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"  弈子 {len(units)} / 羁绊 {len(out.get('traits') or [])} "
        f"/ 装备 {len(out.get('equips') or [])}")
    return out


# ---------------------------------------------------------------- main

def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    ver = resolve_version()
    log(f"金铲铲版本 {ver['version']} / {ver['season']}（配置原文 {ver['season_official']}）"
        f" / mode {ver['mode']} / {ver['name']}")

    if "--check" in sys.argv:
        print(json.dumps({k: v for k, v in ver.items() if k != "raw"},
                         ensure_ascii=False, indent=2))
        return

    meta = {
        "game": "金铲铲之战",
        "version": ver["version"],
        "season": ver["season"],
        "season_official": ver["season_official"],
        "mode": ver["mode"],
        "season_name": ver["name"],
        "lineup_url": ver["lineup"],
        "lib_dir": ver["lib"],
        "fetched": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }

    fetch_official(ver)
    try:
        stats = fetch_datatft()
        meta["stats_fresh"] = True
    except (SourceUnavailable, RuntimeError) as exc:
        log(f"!! {exc}")
        stats = {}
        meta["stats_fresh"] = False
        old = OUT / "datatft_explore.json"
        if old.exists():
            try:
                stats = json.loads(old.read_text(encoding="utf-8"))
                log("   沿用上一份统计快照")
            except json.JSONDecodeError:
                stats = {}
    meta["units"] = len(stats.get("units") or [])
    meta["traits"] = len(stats.get("traits") or [])
    meta["equips"] = len(stats.get("equips") or [])
    (OUT / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")

    log(f"完成，数据目录 {OUT}")


if __name__ == "__main__":
    main()
