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
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

from jcc_season import display_season

BASE = Path(__file__).resolve().parent
OUT = BASE / "sources" / "jcc"

CDN = "https://game.gtimg.cn/images/lol/act/jkzlk"
VERSION_CONF = f"{CDN}/js/config/versiondataconfig.js"
LINEUP_TPL = ("https://game.gtimg.cn/images/lol/act/jkzlkauto/json/lineupJson/"
              "m{mode}/{channel}/{season}/lineup_detail_total.json")
DATATFT = "https://api.datatft.com/data/explore"

# 官方阵容库地址规则里的固定值：金铲铲当前渠道 11
CHANNEL = "11"

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"),
    "Referer": "https://jcc.qq.com/",
}


def log(msg: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def get(url: str, retries: int = 3, timeout: int = 40) -> str:
    last: Exception | None = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as exc:            # noqa: BLE001
            last = exc
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"下载失败 {url}: {last!r}")


def post_json(url: str, body: dict, retries: int = 3) -> dict:
    data = json.dumps(body).encode()
    last: Exception | None = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, data=data, headers={
                **HEADERS, "Content-Type": "application/json",
                "Origin": "https://jcc.datatft.com"})
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception as exc:            # noqa: BLE001
            last = exc
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"请求失败 {url}: {last!r}")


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

STATIC_FILES = ["chess", "trait", "equip", "hex", "mission", "goop", "card"]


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
    """datatft 金铲铲：最近五天、铂金及以上 的对局统计。

    接口偶尔返回空 body（限流 / 维护）。这种情况下绝不覆盖旧快照：
    宁可报错让调用方知道本轮没更新，也不能把上一份可用的统计冲掉。
    """
    log("datatft 统计（api.datatft.com/data/explore）")
    payload = post_json(DATATFT, {})
    body = payload.get("data") or {}
    units = body.get("units") or []
    if not units:
        hint = payload.get("message") or f"code={payload.get('code')}"
        raise RuntimeError(
            f"datatft 返回空统计（{hint}），保留上一次快照；"
            "多为 IP 级限流，隔一段时间再抓")
    out = {
        "_source": DATATFT,
        "_fetched": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "_fetchedAt": payload.get("timestamp"),
        **body,
    }
    (OUT / "datatft_explore.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"  弈子 {len(units)} / 羁绊 {len(body.get('traits') or [])} "
        f"/ 装备 {len(body.get('equips') or [])}")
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
    except RuntimeError as exc:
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
