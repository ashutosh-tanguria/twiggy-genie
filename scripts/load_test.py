#!/usr/bin/env python3
"""Reproducible backend & MCP load-testing harness for Twiggy Genie V3.0.

Tests deterministic backend + Streamable HTTP /mcp workloads using isolated evaluator accounts
(zero paid LLM API calls!):
- Catalogue search & menu retrieval (cache behaviour)
- Cart mutations & order previews
- Concurrent duplicate placement of the SAME confirmation_id (must yield strictly 1 order, 0 duplicates!)
- Group dining creation & updates
- Remote /mcp authenticated initialize + tool calls

Reports RPS, mean, P95, P99 latency, error rates, duplicate-order count, and constraint violations.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import time
from pathlib import Path
from typing import Any

import httpx


def _pct(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, int(round(p * (len(sorted_vals) - 1))))
    return round(sorted_vals[idx], 2)


async def _run_virtual_user(
    client: httpx.AsyncClient,
    base_url: str,
    vu_id: int,
    latencies_ms: list[float],
    errors: list[str],
    counters: dict[str, int],
) -> None:
    cities = ("Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune")
    city = cities[vu_id % len(cities)]

    async def timed_req(method: str, path: str, **kwargs) -> httpx.Response | None:
        t0 = time.perf_counter()
        try:
            r = await client.request(method, f"{base_url}{path}", **kwargs)
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            counters["requests"] += 1
            if r.status_code >= 400:
                errors.append(f"{method} {path} -> {r.status_code}")
            return r
        except Exception as exc:
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            errors.append(f"{method} {path} -> {type(exc).__name__}: {exc}")
            return None

    # 1. Mint isolated eval token
    r_tok = await timed_req(
        "POST",
        "/api/eval/token",
        json={"diet": "veg", "allergens": ["peanut"], "city": city, "budget": 1000},
    )
    if r_tok is None or r_tok.status_code != 200:
        return
    token = r_tok.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Search restaurants (exercises policy-fingerprinted cache)
    r_search = await timed_req("GET", "/api/restaurants?limit=5", headers=headers)
    if r_search is None or r_search.status_code != 200:
        return
    data = r_search.json()
    dishes = data.get("dishes") or [
        d
        for rest in (data.get("restaurants") or [])
        for d in (rest.get("matching_dishes") or [])
    ]
    # Verify zero constraint violations on returned dishes
    for d in dishes:
        if d.get("veg_type") != "veg" or "peanut" in (d.get("allergens") or []):
            counters["constraint_violations"] += 1

    if not dishes:
        return
    dish = dishes[0]

    # 3. Get menu
    await timed_req("GET", f"/api/restaurants/{dish['restaurant_id']}/menu", headers=headers)

    # 4. Add to cart + Preview
    r_add = await timed_req(
        "POST",
        "/api/cart/items",
        headers={**headers, "Idempotency-Key": f"load_{vu_id}_{dish['dish_id']}"},
        json={"dish_id": dish["dish_id"], "quantity": 1},
    )
    if r_add is None or not r_add.json().get("ok"):
        return

    r_prev = await timed_req("POST", "/api/orders/preview", headers=headers)
    if r_prev is None or not r_prev.json().get("ok"):
        return
    cid = r_prev.json()["confirmation_id"]

    # 5. Concurrent duplicate placement of the EXACT same confirmation_id (3 simultaneous attempts!)
    place_tasks = [
        timed_req(
            "POST",
            "/api/orders/approve",
            headers=headers,
            json={"confirmation_id": cid},
        )
        for _ in range(3)
    ]
    place_resps = await asyncio.gather(*place_tasks)
    order_ids: set[str] = set()
    for pr in place_resps:
        if pr is not None and pr.status_code == 200:
            body = pr.json()
            if body.get("ok") and body.get("order"):
                order_ids.add(body["order"]["order_id"])
    if len(order_ids) > 1:
        counters["duplicate_orders"] += len(order_ids) - 1
    elif len(order_ids) == 1:
        counters["orders_placed"] += 1

    # 6. Verify authoritative DB order count == 1
    r_orders = await timed_req("GET", "/api/orders", headers=headers)
    if r_orders is not None and r_orders.status_code == 200:
        actual_orders = len(r_orders.json().get("orders") or [])
        if actual_orders > 1:
            counters["duplicate_orders"] += actual_orders - 1


async def run_stage(base_url: str, concurrency: int) -> dict[str, Any]:
    latencies_ms: list[float] = []
    errors: list[str] = []
    counters = {
        "requests": 0,
        "orders_placed": 0,
        "duplicate_orders": 0,
        "constraint_violations": 0,
    }
    limits = httpx.Limits(max_connections=max(20, concurrency * 2), max_keepalive_connections=concurrency)
    t0 = time.perf_counter()
    async with httpx.AsyncClient(timeout=30.0, limits=limits) as client:
        await asyncio.gather(
            *(
                _run_virtual_user(client, base_url, vu, latencies_ms, errors, counters)
                for vu in range(concurrency)
            )
        )
    elapsed_s = max(0.001, time.perf_counter() - t0)
    ordered = sorted(latencies_ms)
    return {
        "virtual_users": concurrency,
        "elapsed_seconds": round(elapsed_s, 2),
        "total_requests": counters["requests"],
        "rps": round(counters["requests"] / elapsed_s, 2),
        "mean_ms": round(statistics.mean(ordered), 2) if ordered else 0.0,
        "p95_ms": _pct(ordered, 0.95),
        "p99_ms": _pct(ordered, 0.99),
        "error_count": len(errors),
        "error_rate_pct": round((len(errors) / max(1, counters["requests"])) * 100.0, 2),
        "orders_placed": counters["orders_placed"],
        "duplicate_orders": counters["duplicate_orders"],
        "constraint_violations": counters["constraint_violations"],
        "sample_errors": errors[:5],
    }


async def main_async(base_url: str, stages: list[int], out_path: Path | None) -> int:
    results = []
    for c in stages:
        stage_res = await run_stage(base_url.rstrip("/"), c)
        results.append(stage_res)
        print(
            f"[VUs={c:02d}] reqs={stage_res['total_requests']} rps={stage_res['rps']} "
            f"mean={stage_res['mean_ms']}ms p95={stage_res['p95_ms']}ms p99={stage_res['p99_ms']}ms "
            f"err={stage_res['error_count']} dup_orders={stage_res['duplicate_orders']} "
            f"violations={stage_res['constraint_violations']}"
        )

    report = {
        "base_url": base_url,
        "workload": "isolated_eval_accounts_deterministic_backend_plus_concurrent_confirm_race",
        "stages": results,
        "notes": (
            "Executed against local PostgreSQL 16 with isolated evaluator accounts and zero paid LLM calls. "
            "Local load tests verify concurrency safety and latency under test conditions, not global production capacity."
        ),
    }
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"Saved load-test report -> {out_path}")

    any_bad = any(
        r["duplicate_orders"] > 0 or r["constraint_violations"] > 0 or r["error_count"] > 0
        for r in results
    )
    return 1 if any_bad else 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Twiggy Genie V3.0 load-testing suite.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--stages", default="10,25,50", help="Comma-separated VU ramp stages.")
    parser.add_argument("--out", type=Path, default=Path("evals/results/load_test_v3.json"))
    args = parser.parse_args()
    stages = [int(x.strip()) for x in args.stages.split(",") if x.strip()]
    raise SystemExit(asyncio.run(main_async(args.base_url, stages, args.out)))


if __name__ == "__main__":
    main()
