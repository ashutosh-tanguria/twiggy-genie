#!/usr/bin/env python3
"""Reproducible local performance & optimization benchmark for Twiggy Genie.

Compares uncached vs cached catalogue search/menu latency on real PostgreSQL (`pgserver`),
measures read-only cache hit rate, and quantifies tool-schema & tool-result token savings
achieved by LangGraph deterministic capability routing + compact tool projection.

NOTE: This measures local backend/orchestration efficiency only — it is NOT a substitute
for live LLM 40-intent evaluations (`evals/run_evals.py`).
"""

from __future__ import annotations

import asyncio
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pgserver  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402

from backend.app.agent_graph import compact_tool_result_for_llm, route_turn_capability  # noqa: E402
from backend.app.auth import authenticate_token, create_evaluator_token  # noqa: E402
from backend.app.cache import (  # noqa: E402
    get_cache_metrics,
    invalidate_catalogue_caches,
    reset_cache_metrics,
)
from backend.app.commerce import get_menu_service, search_restaurants_service  # noqa: E402
from backend.app.config import get_settings  # noqa: E402
from backend.app.db import configure_db, get_session_factory  # noqa: E402
from backend.app.mcp_server import get_genie_tool_schemas  # noqa: E402
from backend.app.schemas import EvalTokenRequest  # noqa: E402
from backend.app.seed import seed_catalogue  # noqa: E402


async def run_benchmark() -> dict:
    with tempfile.TemporaryDirectory(prefix="twiggy_bench_") as tmpdir:
        pg = pgserver.get_server(str(Path(tmpdir) / "pgdata"))
        try:
            pg_uri = pg.get_uri().replace("postgresql://", "postgresql+psycopg://", 1)
            import os

            os.environ["DATABASE_URL"] = pg_uri
            get_settings.cache_clear()
            configure_db(pg_uri)

            alembic_cfg = Config(str(ROOT / "alembic.ini"))
            command.upgrade(alembic_cfg, "head")

            with get_session_factory()() as db:
                seed_catalogue(db)
                tok = create_evaluator_token(
                    db, EvalTokenRequest(diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)
                )
                user, _ = authenticate_token(db, tok)

                # 1. Cold (uncached) latency across 20 representative search + menu calls
                cold_latencies = []
                queries = [
                    ("dosa", 350),
                    ("biryani", 400),
                    ("paneer", 350),
                    ("chinese", 400),
                    ("dessert", 200),
                ]
                for _ in range(4):
                    for q, mp in queries:
                        invalidate_catalogue_caches()
                        t0 = time.perf_counter()
                        search_restaurants_service(db, user, query=q, max_price=mp)
                        cold_latencies.append((time.perf_counter() - t0) * 1000)

                # 2. Warm (cached) latency across same 20 calls
                invalidate_catalogue_caches()
                reset_cache_metrics()
                # Prime 5 unique queries once, then run 3 repeated rounds (20 calls total -> 75% expected query hit rate)
                warm_latencies = []
                sample_search = None
                sample_menu = None
                for _ in range(4):
                    for q, mp in queries:
                        t0 = time.perf_counter()
                        sample_search = search_restaurants_service(db, user, query=q, max_price=mp)
                        warm_latencies.append((time.perf_counter() - t0) * 1000)
                for _ in range(4):
                    sample_menu = get_menu_service(db, user, "R001")

                cache_stats = get_cache_metrics()

                # 3. Dynamic tool routing schema size reduction (chars / approx tokens)
                all_schemas = await get_genie_tool_schemas()
                full_schema_chars = len(json.dumps(all_schemas))
                route_savings = {}
                for label, msg, cart_v, orders_v in [
                    ("discovery_recommendation", "Bhai spicy veg food under 300", {"items": []}, []),
                    ("cart_management", "Make it two", {"items": [{"dish_id": "D0001"}]}, []),
                    ("order_tracking", "Where is my food?", {"items": []}, [{"order_id": "ORD-1234"}]),
                ]:
                    route, selected = route_turn_capability(msg, cart_v, orders_v)
                    subset = [s for s in all_schemas if s["name"] in set(selected)]
                    sub_chars = len(json.dumps(subset))
                    route_savings[route] = {
                        "tools_sent": len(subset),
                        "tools_total": len(all_schemas),
                        "schema_chars_before": full_schema_chars,
                        "schema_chars_after": sub_chars,
                        "reduction_pct": round((1 - sub_chars / full_schema_chars) * 100, 1),
                    }

                # 4. Compact tool-result projection payload reduction
                raw_search_chars = len(json.dumps(sample_search))
                compact_search_chars = len(json.dumps(compact_tool_result_for_llm("search_restaurants", sample_search)))
                raw_menu_chars = len(json.dumps(sample_menu))
                compact_menu_chars = len(json.dumps(compact_tool_result_for_llm("get_menu", sample_menu)))

                report = {
                    "database": "PostgreSQL (pgserver)",
                    "search_latency_ms": {
                        "cold_uncached_mean_ms": round(statistics.mean(cold_latencies), 2),
                        "warm_cached_mean_ms": round(statistics.mean(warm_latencies), 2),
                        "speedup_factor": round(
                            statistics.mean(cold_latencies) / max(0.01, statistics.mean(warm_latencies)), 1
                        ),
                    },
                    "cache_metrics": cache_stats,
                    "dynamic_tool_routing": route_savings,
                    "tool_result_compaction": {
                        "search_chars_before": raw_search_chars,
                        "search_chars_after": compact_search_chars,
                        "search_reduction_pct": round((1 - compact_search_chars / max(1, raw_search_chars)) * 100, 1),
                        "menu_chars_before": raw_menu_chars,
                        "menu_chars_after": compact_menu_chars,
                        "menu_reduction_pct": round((1 - compact_menu_chars / max(1, raw_menu_chars)) * 100, 1),
                    },
                }
                return report
        finally:
            pg.cleanup()


def main() -> None:
    report = asyncio.run(run_benchmark())
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
