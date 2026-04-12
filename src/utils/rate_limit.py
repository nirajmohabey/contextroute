"""
Lightweight per-IP sliding-window rate limiter (in-memory, FIFO-bounded IP table).
"""
from __future__ import annotations

import time
from collections import OrderedDict
from typing import List


class BoundedIPRateLimiter:
    """
    At most max_ips distinct client IPs are tracked; oldest IP entries are evicted
    when the table is full (FIFO). Each IP keeps request timestamps in the last window.
    """

    def __init__(
        self,
        max_requests_per_minute: int = 30,
        window_seconds: float = 60.0,
        max_tracked_ips: int = 2000,
    ) -> None:
        self._max_req = max(1, int(max_requests_per_minute))
        self._window = float(window_seconds)
        self._max_ips = max(1, int(max_tracked_ips))
        self._by_ip: "OrderedDict[str, List[float]]" = OrderedDict()

    def allow(self, client_ip: str) -> bool:
        now = time.time()
        ip = client_ip or "unknown"
        if ip in self._by_ip:
            self._by_ip.move_to_end(ip)
        else:
            self._by_ip[ip] = []
            while len(self._by_ip) > self._max_ips:
                self._by_ip.popitem(last=False)

        ts = self._by_ip[ip]
        cutoff = now - self._window
        ts[:] = [t for t in ts if t > cutoff]

        if len(ts) >= self._max_req:
            return False
        ts.append(now)
        return True
