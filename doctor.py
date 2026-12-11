#!/usr/bin/env python3
"""连通性自检：逐个数源实探一遍，告诉你在**当前这台机器**上能取到哪些数据。

换机器、换网络、放到 GitHub 上给别人跑时，先执行这个：
  python jcc.py doctor

它只读不写（不落任何快照），每个源给出「可用 / 受限 / 失败」和耗时。
必需源失败才返回非零；可选源失败只影响交叉校验的对照数量，不影响胜率榜出图。
"""

from __future__ import annotations

import time

import datatft
import fetch_dataj
import fetch_h5data
import fetch_jcc
import netutil

# 星级：必需源挂了，榜单就出不来；可选源挂了只降级
REQUIRED = {"官方版本配置", "官方阵容库", "官方资料库", "dataj 阵容"}


def _timed(fn):
    t0 = time.monotonic()
    try:
        ok, detail = fn()
    except netutil.FetchError as exc:
        return False, f"{exc.reason}", time.monotonic() - t0
    except Exception as exc:                    # noqa: BLE001
        return False, f"{type(exc).__name__}: {exc}", time.monotonic() - t0
    return ok, detail, time.monotonic() - t0


def _version_conf():
    ver = fetch_jcc.resolve_version()
    note = ""
    if ver["season_official"] != ver["season"]:
        note = f"，配置原文 {ver['season_official']}"
    return True, f"{ver['season']} {ver['name']} v{ver['version']}（mode {ver['mode']}{note}）"


def _lineup():
    ver = fetch_jcc.resolve_version()
    data = netutil.http_get_json(ver["lineup"], fetch_jcc.HEADERS, retries=1, timeout=15)
    n = len(data.get("lineup_list") or [])
    return (n > 0), f"{n} 套"


def _lib():
    ver = fetch_jcc.resolve_version()
    text = netutil.http_get(f"{ver['lib']}/chess.js", fetch_jcc.HEADERS, retries=1, timeout=15)
    return (len(text) > 1000), f"chess.js {len(text) // 1024} KB"


def _dataj():
    html = netutil.http_get(fetch_dataj.URL, {"Referer": "https://www.dataj.cc/"}, retries=1, timeout=15)
    return (len(html) > 5000), f"页面 {len(html) // 1024} KB"


def _datatft():
    ok, detail = datatft.probe()
    if not ok:
        snap = fetch_h5data.OUT_DIR / "datatft_explore.json"
        if snap.exists():
            age = (time.time() - snap.stat().st_mtime) / 3600
            detail += f"｜沿用快照（{age:.0f} 小时前）"
    return ok, detail


def _h5():
    url = fetch_h5data.h5_url()
    data = netutil.http_get_json(url, fetch_h5data.HEADERS, retries=1, timeout=15)
    heroes, key = fetch_h5data.pick(data, "heros")
    return bool(heroes), f"{url.split('/')[-1]} · {len(heroes)} 弈子（{key or '无 heros* 键'}）"


def _vvvip():
    html = netutil.http_get("https://jccvvvip.com/comps",
                            {"Referer": "https://jccvvvip.com/"}, retries=1, timeout=10)
    return ("__RQ_STATE__" in html), f"页面 {len(html) // 1024} KB，__RQ_STATE__ {'有' if '__RQ_STATE__' in html else '无'}"


def _chrome():
    from pathlib import Path
    import jcc_render
    path = jcc_render.find_chrome()
    return True, f"{Path(path).name}（出图用）"


def main() -> int:
    probes = [
        ("官方版本配置", _version_conf),
        ("官方阵容库", _lineup),
        ("官方资料库", _lib),
        ("dataj 阵容", _dataj),
        ("datatft 统计", _datatft),
        ("datatft 静态包", _h5),
        ("jccvvvip", _vvvip),
        ("无头浏览器", _chrome),
    ]
    print(f"【连通性自检】{time.strftime('%Y-%m-%d %H:%M:%S')}")
    failed_required = []
    for label, fn in probes:
        ok, detail, cost = _timed(fn)
        mark = "✓" if ok else ("✗" if label in REQUIRED else "△")
        print(f"  {mark} {label:12}{cost:5.1f}s  {detail}")
        if not ok and label in REQUIRED:
            failed_required.append(label)

    print()
    if failed_required:
        print(f"必需源失败：{'、'.join(failed_required)}")
        print("  · 检查网络 / 代理；官方 CDN 走 game.gtimg.cn，dataj 走 www.dataj.cc")
        return 1

    print("必需源全部可用，`python jcc.py winrate` 可以正常出图。")
    print("可选源失败时：交叉校验只用剩下的源，日志会写明；不影响榜单。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
