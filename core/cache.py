#!/usr/bin/env python3
"""
Smart caching layer for Jarvis with TTL, LRU eviction, and stats.
"""

import time
import threading
from dataclasses import dataclass, field
from typing import Any, Optional
from collections import OrderedDict
from config import DEFAULT_CONFIG


@dataclass
class CacheEntry:
    value: Any
    expires_at: float
    hits: int = 0
    created_at: float = field(default_factory=time.time)


class Cache:
    """Thread-safe LRU cache with TTL support."""

    def __init__(
        self,
        max_size: int = None,
        default_ttl: int = None,
    ):
        self.max_size = max_size or DEFAULT_CONFIG.max_cache_size
        self.default_ttl = default_ttl or DEFAULT_CONFIG.cache_ttl_seconds
        self._cache: OrderedDict[str, CacheEntry] = OrderedDict()
        self._lock = threading.RLock()
        self._stats = {
            "hits": 0,
            "misses": 0,
            "evictions": 0,
            "expired": 0,
        }

    def _is_expired(self, entry: CacheEntry) -> bool:
        return time.time() > entry.expires_at

    def _evict_expired(self) -> int:
        """Remove expired entries. Returns count of evicted."""
        now = time.time()
        expired_keys = [k for k, v in self._cache.items() if now > v.expires_at]
        for k in expired_keys:
            del self._cache[k]
            self._stats["expired"] += 1
        return len(expired_keys)

    def _evict_lru(self) -> None:
        """Evict least recently used entry."""
        if self._cache:
            self._cache.popitem(last=False)
            self._stats["evictions"] += 1

    def get(self, key: str) -> Optional[Any]:
        """Get value if exists and not expired."""
        with self._lock:
            self._evict_expired()

            if key not in self._cache:
                self._stats["misses"] += 1
                return None

            entry = self._cache[key]
            if self._is_expired(entry):
                del self._cache[key]
                self._stats["expired"] += 1
                self._stats["misses"] += 1
                return None

            # Move to end (most recently used)
            self._cache.move_to_end(key)
            entry.hits += 1
            self._stats["hits"] += 1
            return entry.value

    def set(self, key: str, value: Any, ttl: int = None) -> None:
        """Set value with TTL."""
        with self._lock:
            self._evict_expired()

            # Remove existing to update position
            if key in self._cache:
                del self._cache[key]

            # Evict LRU if at capacity
            while len(self._cache) >= self.max_size:
                self._evict_lru()

            ttl = ttl or self.default_ttl
            entry = CacheEntry(
                value=value,
                expires_at=time.time() + ttl,
            )
            self._cache[key] = entry

    def delete(self, key: str) -> bool:
        """Delete a key. Returns True if existed."""
        with self._lock:
            if key in self._cache:
                del self._cache[key]
                return True
            return False

    def clear(self) -> None:
        """Clear all entries."""
        with self._lock:
            self._cache.clear()

    def get_stats(self) -> dict:
        """Get cache statistics."""
        with self._lock:
            total = self._stats["hits"] + self._stats["misses"]
            hit_rate = self._stats["hits"] / total if total > 0 else 0
            return {
                **self._stats,
                "size": len(self._cache),
                "max_size": self.max_size,
                "hit_rate": round(hit_rate, 3),
            }

    def keys(self) -> list[str]:
        """Get all valid keys."""
        with self._lock:
            self._evict_expired()
            return list(self._cache.keys())


# Global cache instances
_ai_cache: Optional[Cache] = None
_memory_cache: Optional[Cache] = None
_tool_cache: Optional[Cache] = None


def get_ai_cache() -> Cache:
    global _ai_cache
    if _ai_cache is None:
        _ai_cache = Cache(
            max_size=DEFAULT_CONFIG.max_cache_size,
            default_ttl=DEFAULT_CONFIG.cache_ttl_seconds,
        )
    return _ai_cache


def get_memory_cache() -> Cache:
    global _memory_cache
    if _memory_cache is None:
        _memory_cache = Cache(
            max_size=DEFAULT_CONFIG.max_cache_size // 2,
            default_ttl=DEFAULT_CONFIG.cache_ttl_seconds * 2,
        )
    return _memory_cache


def get_tool_cache() -> Cache:
    global _tool_cache
    if _tool_cache is None:
        _tool_cache = Cache(
            max_size=DEFAULT_CONFIG.max_cache_size // 4,
            default_ttl=60,  # Short TTL for tool results
        )
    return _tool_cache


def invalidate_all_caches() -> None:
    """Invalidate all caches (e.g., after memory write)."""
    for cache in [_ai_cache, _memory_cache, _tool_cache]:
        if cache:
            cache.clear()


def get_all_cache_stats() -> dict:
    """Get stats for all caches."""
    return {
        "ai": get_ai_cache().get_stats() if _ai_cache else {"size": 0},
        "memory": get_memory_cache().get_stats() if _memory_cache else {"size": 0},
        "tool": get_tool_cache().get_stats() if _tool_cache else {"size": 0},
    }
