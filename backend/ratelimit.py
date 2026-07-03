"""
In-process rate limiting
-------------------------
A dependency-free, thread-safe sliding-window rate limiter — same philosophy as
auth.py (standard library only, no Redis/limits/slowapi). It stops a single
caller from spamming the expensive endpoints (video analysis + optional LLM
coaching, which cost real compute and API tokens) or brute-forcing auth.

Keying is done by the caller (see backend/main.py): the signed-in user's email
when a valid session token is present, otherwise the client IP — so a logged-in
user can't dodge their limit by dropping the header, and anonymous callers are
still bounded per IP.

A rule is "<count>/<unit>", combined with ',' or ';':
    "5/minute,50/day"   ->  at most 5 requests per 60 s AND 50 per day
Every rule must pass; the returned Retry-After is the longest wait across the
rules that would deny.

Scope / caveat: state is per process. With one uvicorn worker (the default here)
that's exact; run multiple workers and each holds its own counters, so the
effective limit multiplies by the worker count. For a multi-worker/multi-host
deployment, back this with a shared store (Redis) instead.
"""
from __future__ import annotations

import bisect
import math
import re
import threading
import time
from typing import Dict, List, Optional, Tuple

_UNITS = {
    "second": 1, "sec": 1, "s": 1,
    "minute": 60, "min": 60, "m": 60,
    "hour": 3600, "hr": 3600, "h": 3600,
    "day": 86400, "d": 86400,
}


def parse_rules(spec: str) -> List[Tuple[int, int]]:
    """Parse a spec like "5/minute,50/day" into [(5, 60), (50, 86400)].

    Empty / falsy spec -> [] (limiter disabled). Raises ValueError on a
    malformed rule so a bad env var fails loudly at startup, not silently.
    """
    rules: List[Tuple[int, int]] = []
    for part in re.split(r"[;,]", spec or ""):
        part = part.strip()
        if not part:
            continue
        try:
            count_s, unit_s = part.split("/")
            count = int(count_s.strip())
            window = _UNITS[unit_s.strip().lower()]
        except (ValueError, KeyError):
            raise ValueError(
                f"Invalid rate-limit rule {part!r}. Use e.g. '5/minute' or '50/day'."
            )
        if count <= 0:
            raise ValueError(f"Rate-limit count must be positive in {part!r}.")
        rules.append((count, window))
    return rules


class RateLimiter:
    """Sliding-window limiter over one or more (count, window) rules.

    hit(key) records an allowed request and returns None; when a rule is
    exceeded it records nothing and returns the seconds to wait (Retry-After).
    """

    def __init__(self, spec: str, name: str = "rl", max_keys: int = 50_000):
        self.rules = sorted(parse_rules(spec), key=lambda r: r[1])
        self.longest = max((w for _, w in self.rules), default=0)
        self.name = name
        self.max_keys = max_keys
        self._hits: Dict[str, List[float]] = {}
        self._lock = threading.Lock()

    @property
    def enabled(self) -> bool:
        return bool(self.rules)

    def hit(self, key: str) -> Optional[float]:
        """Consume one request for `key`. Returns None if allowed, else the
        number of seconds until it would be allowed again."""
        if not self.rules:
            return None
        now = time.monotonic()
        with self._lock:
            times = self._hits.get(key)
            if times is None:
                times = []
                self._hits[key] = times

            # Drop timestamps older than the longest window we care about.
            cutoff = now - self.longest
            if times and times[0] < cutoff:
                del times[: bisect.bisect_left(times, cutoff)]

            # Every rule must have headroom; find the longest wait if not.
            wait = 0.0
            for limit, window in self.rules:
                start = now - window
                i = bisect.bisect_left(times, start)
                if len(times) - i >= limit:
                    # times[i] is the oldest hit inside this window; once it
                    # ages out (at times[i] + window) there is room again.
                    wait = max(wait, times[i] + window - now)

            if wait > 0:
                return wait

            times.append(now)
            self._maybe_sweep(now)
            return None

    def _maybe_sweep(self, now: float) -> None:
        """Bound memory: when the key table grows large, drop keys whose most
        recent hit has aged past the longest window."""
        if len(self._hits) <= self.max_keys:
            return
        cutoff = now - self.longest
        for k in [k for k, v in self._hits.items() if not v or v[-1] < cutoff]:
            del self._hits[k]


def retry_after_seconds(wait: float) -> int:
    """Whole-second Retry-After value (always >= 1 so clients back off)."""
    return max(1, int(math.ceil(wait)))


if __name__ == "__main__":
    # Self-test: 3 requests/second, 4th within the window is denied.
    rl = RateLimiter("3/second", name="demo")
    results = [rl.hit("k") for _ in range(4)]
    print("first three allowed:", all(r is None for r in results[:3]))
    print("fourth denied, retry_after:", results[3] is not None,
          None if results[3] is None else round(results[3], 3))
    print("separate key unaffected:", rl.hit("other") is None)
