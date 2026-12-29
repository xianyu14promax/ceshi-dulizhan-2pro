"""登录失败限流（前台 / 后台共用）。

按 ``(endpoint_tag, account.lower(), remote_addr)`` 在 5 分钟滑动窗口内统计密码校验失败次数，
满 8 次后拒绝后续尝试，返回剩余等待秒数；登录成功后立即清零该键计数。
"""
from __future__ import annotations

import math
import threading
import time

WINDOW_SECONDS = 300
MAX_FAILURES = 8

_lock = threading.Lock()
_failures: dict[tuple[str, str, str], list[float]] = {}


def _key(tag: str, account: str, remote_addr: str | None):
    return str(tag or ""), str(account or "").strip().lower(), str(remote_addr or "")


def _prune_locked(now: float) -> None:
    for k in list(_failures.keys()):
        kept = [t for t in _failures[k] if now - t < WINDOW_SECONDS]
        if kept:
            _failures[k] = kept
        else:
            _failures.pop(k, None)


def login_retry_after(tag: str, account: str, remote_addr: str | None) -> int:
    """返回仍需等待的秒数；0 表示允许尝试。"""
    key = _key(tag, account, remote_addr)
    now = time.time()
    with _lock:
        _prune_locked(now)
        arr = _failures.get(key, [])
        if len(arr) >= MAX_FAILURES:
            return max(1, int(math.ceil(arr[0] + WINDOW_SECONDS - now)))
        return 0


def record_login_failure(tag: str, account: str, remote_addr: str | None) -> None:
    key = _key(tag, account, remote_addr)
    now = time.time()
    with _lock:
        _prune_locked(now)
        arr = _failures.get(key, [])
        arr.append(now)
        _failures[key] = arr[-MAX_FAILURES - 2:]


def clear_login_failures(tag: str, account: str, remote_addr: str | None) -> None:
    key = _key(tag, account, remote_addr)
    with _lock:
        _failures.pop(key, None)


def reset_all_login_failures() -> None:
    """仅供测试清理状态使用。"""
    with _lock:
        _failures.clear()