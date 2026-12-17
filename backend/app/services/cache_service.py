"""
Thread-safe in-memory TTL cache for hot Command Center dashboard read paths.

Designed for single-instance / multi-worker deployments without introducing an
unnecessary Redis dependency:
- Keyed deterministically by query scope (e.g., include_demo, incident_id, filters)
- Bounded max entry count with oldest-entry eviction
- Immediate prefix invalidation (e.g., 'dashboard:') on operational writes so
  live disaster state never goes stale after mutations
"""

from __future__ import annotations

from collections import OrderedDict
from copy import deepcopy
import threading
import time
from typing import Any, Callable, Optional, TypeVar

T = TypeVar("T")


class TTLCache:
    """Thread-safe bounded TTL cache with prefix invalidation and hit/miss telemetry."""

    def __init__(self, max_entries: int = 256) -> None:
        self._max_entries = max(16, int(max_entries))
        self._lock = threading.RLock()
        # key -> (expires_at_monotonic, stored_value)
        self._entries: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self._hits = 0
        self._misses = 0

    def get(self, key: str) -> Optional[Any]:
        now = time.monotonic()
        with self._lock:
            item = self._entries.get(key)
            if item is None:
                self._misses += 1
                return None
            expires_at, val = item
            if now >= expires_at:
                self._entries.pop(key, None)
                self._misses += 1
                return None
            self._entries.move_to_end(key)
            self._hits += 1
            return deepcopy(val)

    def set(self, key: str, value: Any, ttl_seconds: float = 15.0) -> None:
        ttl = max(0.5, float(ttl_seconds))
        expires_at = time.monotonic() + ttl
        with self._lock:
            self._entries[key] = (expires_at, deepcopy(value))
            self._entries.move_to_end(key)
            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)

    def get_or_compute(
        self,
        key: str,
        ttl_seconds: float,
        compute_fn: Callable[[], T],
        use_cache: bool = True,
    ) -> T:
        if not use_cache:
            return compute_fn()
        cached = self.get(key)
        if cached is not None:
            return cached
        fresh = compute_fn()
        self.set(key, fresh, ttl_seconds=ttl_seconds)
        return fresh

    def invalidate_prefix(self, prefix: str) -> int:
        with self._lock:
            victim_keys = [k for k in self._entries if k.startswith(prefix)]
            for k in victim_keys:
                self._entries.pop(k, None)
            return len(victim_keys)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def stats(self) -> dict[str, Any]:
        with self._lock:
            total = self._hits + self._misses
            return {
                "entries": len(self._entries),
                "max_entries": self._max_entries,
                "hits": self._hits,
                "misses": self._misses,
                "hit_rate": round(self._hits / total, 4) if total > 0 else 0.0,
            }


dashboard_cache = TTLCache(max_entries=256)


def invalidate_dashboard_cache() -> int:
    """Purge cached Command Center overview, map, intelligence, and telemetry read models."""
    return dashboard_cache.invalidate_prefix("dashboard:")
