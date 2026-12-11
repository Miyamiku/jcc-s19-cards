"""统一的 HTTP 请求层：超时、退避重试、按域限速、拒绝原因分类。

所有抓取脚本共用这一份，目的是让「换一台机器 / 换一个网络」时行为一致：
只用 Python 标准库，不依赖浏览器、本地缓存、代理或任何个人凭据。

约定：
- 只对**可能临时**的故障重试：连接失败、超时、HTTP 5xx、429
- 4xx 其余状态码、以及响应体里的明确拒绝，立即失败（重试没有意义，还会加重限流）
- 默认按域名限速，同一 host 两次请求至少间隔 MIN_INTERVAL 秒
- 错误信息带响应体片段，方便在日志里直接看出对方说了什么
"""

from __future__ import annotations

import json
import os
import random
import socket
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

TIMEOUT = 40
RETRIES = 3
MIN_INTERVAL = 1.0          # 同一域名的最小请求间隔（秒）

_last_hit: dict[str, float] = {}


class FetchError(RuntimeError):
    """抓取失败。rejected=True 表示对方明确拒绝，重试无用。"""

    def __init__(self, url: str, reason: str, rejected: bool = False):
        super().__init__(f"{reason} <- {url}")
        self.url = url
        self.reason = reason
        self.rejected = rejected


def _wait(host: str) -> None:
    """按域名控制节奏，顺带加一点抖动，避免多脚本同时打同一个站。"""
    last = _last_hit.get(host)
    if last is not None:
        gap = MIN_INTERVAL - (time.monotonic() - last)
        if gap > 0:
            time.sleep(gap + random.uniform(0, 0.3))
    _last_hit[host] = time.monotonic()


def _transient(exc: BaseException) -> bool:
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code >= 500 or exc.code == 429
    return isinstance(exc, (urllib.error.URLError, socket.timeout, TimeoutError,
                            ConnectionError, OSError))


def _body_snippet(exc: urllib.error.HTTPError) -> str:
    try:
        raw = exc.read().decode("utf-8", "replace")
    except Exception:                     # noqa: BLE001
        return exc.reason if isinstance(exc.reason, str) else str(exc.reason)
    return " ".join(raw.split())[:200]


def _request(url: str, data: bytes | None, headers: dict, timeout: int,
             retries: int) -> bytes:
    host = urlsplit(url).netloc
    base = {"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"}
    base.update(headers)

    last: BaseException | None = None
    for attempt in range(max(1, retries)):
        _wait(host)
        req = urllib.request.Request(url, data=data, headers=base)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            snippet = _body_snippet(exc)
            last = FetchError(url, f"HTTP {exc.code} {snippet}", rejected=not _transient(exc))
            if not _transient(exc):
                raise last from exc
        except BaseException as exc:      # noqa: BLE001
            last = exc
            if not _transient(exc):
                raise FetchError(url, f"{type(exc).__name__}: {exc}") from exc
        if attempt + 1 < max(1, retries):
            time.sleep(1.2 * (2 ** attempt) + random.uniform(0, 0.6))   # 1.2 / 2.4 / 4.8s
    raise FetchError(url, f"尝试 {max(1, retries)} 次仍失败：{last}")


def http_get(url: str, headers: dict | None = None, timeout: int = TIMEOUT,
             retries: int = RETRIES, encoding: str = "utf-8") -> str:
    """GET 文本。charset 一律按 utf-8 解，取不到就替换。"""
    return _request(url, None, headers or {}, timeout, retries).decode(encoding, "replace")


def http_get_json(url: str, headers: dict | None = None, timeout: int = TIMEOUT,
                  retries: int = RETRIES):
    return json.loads(http_get(url, headers, timeout, retries))


def http_post_json(url: str, body: dict | None = None, headers: dict | None = None,
                   timeout: int = TIMEOUT, retries: int = RETRIES) -> dict:
    """POST JSON，返回解析后的对象（不看 success 字段，交给调用方判断）。"""
    hdrs = {"Content-Type": "application/json", "Accept": "application/json"}
    hdrs.update(headers or {})
    raw = _request(url, json.dumps(body or {}).encode(), hdrs, timeout, retries)
    text = raw.decode("utf-8", "replace")
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise FetchError(url, f"响应不是 JSON：{' '.join(text.split())[:160]}") from exc


def env_headers(*pairs: str) -> dict:
    """从环境变量取可选凭据，例如 env_headers('DATATFT_COOKIE', 'Cookie')。

    凭据只从运行环境读，不进仓库；拿不到就返回空，不影响匿名可用的抓取。
    """
    out = {}
    for name, header in zip(pairs[::2], pairs[1::2]):
        val = os.environ.get(name)
        if val:
            out[header] = val
    return out
