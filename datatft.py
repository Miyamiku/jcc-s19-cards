"""datatft 金铲铲统计源（api.datatft.com/data/explore）。

这个接口是**私有的**：没有站点签名的请求一律返回
  {"success": false, "message": "系统异常，请联系站长协助处理~，<你的出口 IP>"}
（2026-12-11 用三种请求体实测，结果一致）。这是「被拒」，不是临时故障，重试无意义。

无头浏览器也救不了：Chrome 渲染 `jcc.datatft.com/comps` 与 `/units` 后，1 MB 的 DOM 里
没有任何数据卡片，站点自身请求同样被拒。所以这里**不引入浏览器依赖**——否则换台机器
还得装 Chrome，照样拿不到数据。

可用性分三种情况，调用方据此降级：
  1. 网络未被限流：直接拿到 20 万+ 局的弈子统计（新机器首次运行通常是这种）
  2. 被限流 / 无签名：抛 SourceUnavailable，上层沿用旧快照并在状态里标「受限」
  3. 有站点登录态或私有 token：从环境变量 DATATFT_COOKIE / DATATFT_TOKEN 读，重试一次
"""

from __future__ import annotations

from datetime import datetime

import netutil

API = "https://api.datatft.com/data/explore"
PAGE = "https://jcc.datatft.com/units"

HEADERS = {
    "Referer": "https://jcc.qq.com/",
    "Origin": "https://jcc.datatft.com",
}


class SourceUnavailable(RuntimeError):
    """当前拿不到这份数据（被拒 / 限流 / 网络不通），应降级而不是覆盖旧快照。"""


def _headers() -> dict:
    hdrs = dict(HEADERS)
    hdrs.update(netutil.env_headers(
        "DATATFT_COOKIE", "Cookie",
        "DATATFT_TOKEN", "X-Token"))
    return hdrs


def fetch_explore(retries: int = 2) -> dict:
    """取弈子 / 羁绊 / 装备统计。失败抛 SourceUnavailable，绝不返回空壳。"""
    try:
        payload = netutil.http_post_json(API, {}, _headers(), retries=retries)
    except netutil.FetchError as exc:
        reason = exc.reason
        if exc.rejected:
            reason = f"接口拒绝（可能需要签名或已被限流）：{reason}"
        raise SourceUnavailable(reason) from exc

    body = payload.get("data") or {}
    units = body.get("units") or []
    if units:
        return {
            "_source": API,
            "_fetched": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "_fetchedAt": payload.get("timestamp"),
            **body,
        }

    msg = " ".join(str(payload.get("message") or "").split())
    if "站长" in msg or "系统异常" in msg:
        raise SourceUnavailable(f"接口拒绝了本机（缺签名 / IP 限流）：{msg}")
    raise SourceUnavailable(f"接口返回空统计：{msg or '没有 units 字段'}")


def probe() -> tuple[bool, str]:
    """给 `jcc.py doctor` 用：只探测不落盘，返回 (是否可用, 说明)。"""
    try:
        data = fetch_explore(retries=1)
    except SourceUnavailable as exc:
        return False, str(exc)
    base = (data.get("base") or {}).get("count") or 0
    return True, f"{len(data.get('units') or [])} 弈子 · {base:,} 局"
