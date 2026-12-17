import asyncio
from collections import OrderedDict
import hashlib
import json
import time
from typing import Any, Dict, Optional, Tuple


class AsyncTTLCache:
    """Thread/async-safe bounded LRU+TTL in-memory cache for read-only tool outputs."""

    def __init__(self, default_ttl: float = 45.0, max_entries: int = 256):
        self.default_ttl = default_ttl
        self.max_entries = max_entries
        self._store: OrderedDict[str, Tuple[float, Any]] = OrderedDict()
        self._lock = asyncio.Lock()
        self._hits = 0
        self._misses = 0

    @staticmethod
    def build_key(tool_name: str, args: Dict[str, Any]) -> str:
        canonical = json.dumps(args or {}, sort_keys=True, default=str)
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]
        return f"{tool_name}:{digest}"

    async def get(self, key: str) -> Tuple[bool, Any]:
        async with self._lock:
            item = self._store.get(key)
            if not item:
                self._misses += 1
                return False, None
            expires_at, val = item
            if time.monotonic() > expires_at:
                del self._store[key]
                self._misses += 1
                return False, None
            self._store.move_to_end(key)
            self._hits += 1
            return True, val

    async def set(self, key: str, value: Any, ttl: Optional[float] = None) -> None:
        effective_ttl = self.default_ttl if ttl is None else ttl
        if effective_ttl <= 0:
            return
        async with self._lock:
            expires_at = time.monotonic() + effective_ttl
            self._store[key] = (expires_at, value)
            self._store.move_to_end(key)
            while len(self._store) > self.max_entries:
                self._store.popitem(last=False)

    async def clear(self) -> None:
        async with self._lock:
            self._store.clear()

    def stats(self) -> Dict[str, int]:
        return {
            "entries": len(self._store),
            "hits": self._hits,
            "misses": self._misses,
        }


_GLOBAL_TOOL_CACHE = AsyncTTLCache()


def get_tool_cache() -> AsyncTTLCache:
    return _GLOBAL_TOOL_CACHE
