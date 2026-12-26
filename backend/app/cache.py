"""Thread-safe TTL + LRU cache strictly for read-only catalogue & search projections.

SECURITY INVARIANT:
- NEVER caches authentication state, user profiles, active carts, chat restrictions,
  confirmation tokens, order previews, or order placement / cancellation decisions.
- Search / menu cache keys ALWAYS include the complete server-computed EffectivePolicy
  fingerprint (city, diet, sorted excluded allergens, effective budget, max ETA,
  enforce_open_hours, user coordinates) plus catalogue generation counter, making
  cross-user or policy leakage impossible.
"""

from __future__ import annotations

import copy
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CachedDishRecord:
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: tuple[str, ...]
    price: int
    prep_minutes: int
    rating: float


@dataclass(frozen=True)
class CachedRestaurantRecord:
    id: str
    name: str
    city: str
    cuisine: str
    # NOTE: raw untrusted `description` is intentionally omitted even from cache DTOs!
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    dishes: tuple[CachedDishRecord, ...]


class TTLLRUCache:
    def __init__(self, max_entries: int = 256, ttl_seconds: float = 60.0) -> None:
        self._max_entries = max(16, max_entries)
        self._ttl_seconds = max(1.0, ttl_seconds)
        self._lock = threading.Lock()
        self._store: OrderedDict[Any, tuple[float, Any]] = OrderedDict()
        self._hits = 0
        self._misses = 0
        self._evictions = 0

    def get(self, key: Any, *, clone: bool = True) -> Any | None:
        now = time.monotonic()
        with self._lock:
            item = self._store.get(key)
            if item is None:
                self._misses += 1
                return None
            expires_at, value = item
            if now >= expires_at:
                del self._store[key]
                self._misses += 1
                return None
            self._store.move_to_end(key)
            self._hits += 1
            return copy.deepcopy(value) if clone else value

    def set(self, key: Any, value: Any, *, ttl_seconds: float | None = None, clone: bool = True) -> None:
        ttl = self._ttl_seconds if ttl_seconds is None else max(0.5, ttl_seconds)
        expires_at = time.monotonic() + ttl
        stored = copy.deepcopy(value) if clone else value
        with self._lock:
            self._store[key] = (expires_at, stored)
            self._store.move_to_end(key)
            while len(self._store) > self._max_entries:
                self._store.popitem(last=False)
                self._evictions += 1

    def clear(self) -> None:
        with self._lock:
            self._store.clear()

    def reset_stats(self) -> None:
        with self._lock:
            self._hits = 0
            self._misses = 0
            self._evictions = 0

    def stats(self) -> dict[str, Any]:
        with self._lock:
            total = self._hits + self._misses
            hit_rate = round((self._hits / total) * 100.0, 2) if total > 0 else 0.0
            return {
                "hits": self._hits,
                "misses": self._misses,
                "requests": total,
                "hit_rate_pct": hit_rate,
                "size": len(self._store),
                "evictions": self._evictions,
            }


_catalogue_generation = 0
_gen_lock = threading.Lock()

# 1) Immutable catalogue DTO cache per city (and per restaurant_id)
catalogue_city_cache = TTLLRUCache(max_entries=32, ttl_seconds=120.0)
catalogue_restaurant_cache = TTLLRUCache(max_entries=256, ttl_seconds=120.0)

# 2) Policy-fingerprinted read-only query cache for search_restaurants & get_menu
read_query_cache = TTLLRUCache(max_entries=512, ttl_seconds=60.0)


def get_catalogue_generation() -> int:
    with _gen_lock:
        return _catalogue_generation


def invalidate_catalogue_caches() -> int:
    """Invalidate all read-only catalogue & query caches (e.g., after re-seeding or DB change)."""
    global _catalogue_generation
    with _gen_lock:
        _catalogue_generation += 1
        gen = _catalogue_generation
    catalogue_city_cache.clear()
    catalogue_restaurant_cache.clear()
    read_query_cache.clear()
    return gen


def get_cache_metrics() -> dict[str, Any]:
    city_s = catalogue_city_cache.stats()
    rest_s = catalogue_restaurant_cache.stats()
    query_s = read_query_cache.stats()
    total_hits = city_s["hits"] + rest_s["hits"] + query_s["hits"]
    total_reqs = city_s["requests"] + rest_s["requests"] + query_s["requests"]
    return {
        "generation": get_catalogue_generation(),
        "overall_hit_rate_pct": round((total_hits / total_reqs) * 100.0, 2) if total_reqs else 0.0,
        "total_hits": total_hits,
        "total_requests": total_reqs,
        "city_catalogue": city_s,
        "restaurant_catalogue": rest_s,
        "read_queries": query_s,
    }


def reset_cache_metrics() -> None:
    catalogue_city_cache.reset_stats()
    catalogue_restaurant_cache.reset_stats()
    read_query_cache.reset_stats()
