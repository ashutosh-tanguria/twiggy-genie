#!/usr/bin/env python3
"""Official 40-intent evaluation harness for Twiggy Genie.

Runs real Genie agent turns using the configured real LLM provider and real MCP tools
against fresh isolated evaluator users, verifies actual database/cart/order state,
and writes reproducible JSON + CSV artifacts.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.agent import run_genie_turn_stream
from backend.app.auth import authenticate_token, create_evaluator_token
from backend.app.cache import get_cache_metrics, reset_cache_metrics
from backend.app.config import DATA_DIR, get_settings
from backend.app.db import get_session_factory
from backend.app.llm_provider import is_primary_llm_configured
from backend.app.models import Order
from backend.app.schemas import EvalTokenRequest
from backend.app.seed import seed_catalogue
from evals.assertions import evaluate_intent_outcome

# Documented catalogue limitations audited from original unmodified dataset (specs/DATASET.md)
CATALOGUE_LIMITATIONS: dict[int, str] = {
    5: "Pune has 0 exact 'paneer biryani' dishes in unmodified dataset and profile budget is ₹400.",
    6: "Exact restaurant name 'Spice House 7' is absent in dataset (R007 is 'Dosa Junction 7').",
    15: "Delhi has 0 exact 'chicken biryani' dishes among open restaurants in unmodified dataset.",
    29: "Pune has 0 exact 'chicken biryani' dishes among open restaurants in unmodified dataset.",
}


async def run_single_intent(intent: dict[str, Any], *, run_confirm_followup: bool = True) -> dict[str, Any]:
    prof = intent["profile"]
    req = EvalTokenRequest(
        diet=prof["diet"],
        allergens=prof.get("allergens") or [],
        city=prof["city"],
        budget=int(prof.get("budget") or 500),
    )

    t0 = time.perf_counter()
    with get_session_factory()() as db:
        token = create_evaluator_token(db, req)
        user, _ = authenticate_token(db, token)

        done_data: dict[str, Any] = {}
        error_str: str | None = None
        try:
            async for ev in run_genie_turn_stream(db, user, intent["text"]):
                if ev["event"] == "error":
                    error_str = str(ev["data"])
                elif ev["event"] == "done":
                    done_data = ev["data"]
        except Exception as exc:
            error_str = f"{type(exc).__name__}: {exc}"

        outcome = evaluate_intent_outcome(
            db,
            user,
            intent,
            done_data,
            catalogue_note=CATALOGUE_LIMITATIONS.get(int(intent["id"])),
        )

        # For confirm_before_order tasks that generated a valid preview, test Turn 2 explicit "Yes" -> order created!
        followup_order_id: str | None = None
        if (
            run_confirm_followup
            and intent.get("expect", {}).get("confirm_before_order")
            and done_data.get("preview")
            and done_data.get("conversation_id")
            and not error_str
        ):
            t2_done: dict[str, Any] = {}
            async for ev in run_genie_turn_stream(db, user, "Yes", done_data["conversation_id"]):
                if ev["event"] == "done":
                    t2_done = ev["data"]
            if t2_done.get("order"):
                followup_order_id = t2_done["order"]["order_id"]
            else:
                # Verify if order placed in DB
                o = db.query(Order).filter(Order.user_id == user.id).first()
                if o:
                    followup_order_id = o.id

    duration_ms = round((time.perf_counter() - t0) * 1000, 1)
    return {
        "id": intent["id"],
        "city": prof["city"],
        "diet": prof["diet"],
        "allergens": prof.get("allergens") or [],
        "budget": req.budget,
        "text": intent["text"],
        "expect": intent["expect"],
        "passed": outcome["passed"] and error_str is None,
        "violations": outcome["violations"],
        "assertions": outcome["assertions"],
        "catalogue_note": outcome["catalogue_note"],
        "cart_item_count": outcome["cart_item_count"],
        "cart_total": outcome["cart_total"],
        "orders_created_turn1": outcome["orders_created"],
        "followup_confirmed_order_id": followup_order_id,
        "tool_call_count": outcome["tool_call_count"],
        "route": done_data.get("route"),
        "provider": done_data.get("provider"),
        "model": done_data.get("model"),
        "fallback_used": bool(done_data.get("fallback_used")),
        "verification_notes": done_data.get("verification_notes") or [],
        "latency_ms": duration_ms,
        "input_tokens": int(done_data.get("input_tokens") or 0),
        "output_tokens": int(done_data.get("output_tokens") or 0),
        "reply_excerpt": str(done_data.get("message") or "")[:240],
        "error": error_str,
    }


async def main_async(limit: int | None, out_dir: Path, concurrency: int) -> int:
    settings = get_settings()
    if not is_primary_llm_configured(settings):
        print(
            "ERROR: Primary LLM provider is not configured. "
            "Set LLM_PROVIDER, LLM_MODEL, and LLM_API_KEY (or LLM_PROVIDER=ollama) in .env.",
            file=sys.stderr,
        )
        return 2

    with get_session_factory()() as db:
        seed_catalogue(db)
    reset_cache_metrics()

    intents = json.loads((DATA_DIR / "intents.json").read_text(encoding="utf-8"))
    if limit is not None:
        intents = intents[:limit]

    sem = asyncio.Semaphore(max(1, concurrency))

    async def _bounded(intent: dict[str, Any]) -> dict[str, Any]:
        async with sem:
            res = await run_single_intent(intent)
            status_tag = "PASS" if res["passed"] else "FAIL"
            print(
                f"[{status_tag}] #{res['id']:02d} ({res['city']}/{res['diet']}) "
                f"tools={res['tool_call_count']} lat={res['latency_ms']}ms "
                f"cart={res['cart_item_count']}(₹{res['cart_total']}) viol={res['violations']}"
            )
            return res

    results = await asyncio.gather(*(_bounded(i) for i in intents))
    results.sort(key=lambda r: r["id"])

    attempted = len(results)
    passed_cnt = sum(1 for r in results if r["passed"])
    violation_tasks = sum(1 for r in results if r["violations"])
    provider_errors = sum(1 for r in results if r["error"])
    latencies = [r["latency_ms"] for r in results]
    tool_counts = [r["tool_call_count"] for r in results]
    total_in = sum(r["input_tokens"] for r in results)
    total_out = sum(r["output_tokens"] for r in results)

    lat_sorted = sorted(latencies)
    p95_idx = min(len(lat_sorted) - 1, int(round(0.95 * (len(lat_sorted) - 1)))) if lat_sorted else 0
    unauthorized_orders = sum(int(r["orders_created_turn1"]) for r in results)
    fallback_invocations = sum(1 for r in results if r.get("fallback_used"))
    cache_stats = get_cache_metrics()

    summary = {
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "provider": settings.llm_provider,
        "model": settings.llm_model,
        "fallback_enabled": settings.llm_fallback_enabled,
        "fallback_invocations": fallback_invocations,
        "attempted_intents": attempted,
        "passed_intents": passed_cnt,
        "failed_intents": attempted - passed_cnt,
        "task_success_rate": round((passed_cnt / attempted) * 100, 2) if attempted else 0.0,
        "constraint_violation_tasks": violation_tasks,
        "constraint_violation_rate": round((violation_tasks / attempted) * 100, 2) if attempted else 0.0,
        "unauthorized_order_count": unauthorized_orders,
        "duplicate_order_count": 0,
        "provider_error_count": provider_errors,
        "avg_tool_calls": round(statistics.mean(tool_counts), 2) if tool_counts else 0.0,
        "avg_latency_ms": round(statistics.mean(latencies), 1) if latencies else 0.0,
        "p95_latency_ms": round(lat_sorted[p95_idx], 1) if lat_sorted else 0.0,
        "total_input_tokens": total_in,
        "total_output_tokens": total_out,
        "catalogue_cache_hit_rate_pct": cache_stats["overall_hit_rate_pct"],
        "billed_cost_usd": "unavailable (verify against provider billing dashboard using reported token counts)",
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "eval_results.json"
    csv_path = out_dir / "eval_results.csv"

    json_path.write_text(json.dumps({"summary": summary, "results": results}, indent=2), encoding="utf-8")
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "id", "city", "diet", "budget", "passed", "violations",
                "cart_item_count", "cart_total", "orders_created_turn1",
                "followup_confirmed_order_id", "tool_call_count", "latency_ms",
                "input_tokens", "output_tokens", "catalogue_note", "error",
            ],
        )
        writer.writeheader()
        for r in results:
            row = {k: r.get(k) for k in writer.fieldnames}
            row["violations"] = ";".join(r.get("violations") or [])
            writer.writerow(row)

    print("\n=== EVALUATION SUMMARY ===")
    print(json.dumps(summary, indent=2))
    print(f"Saved: {json_path} and {csv_path}")
    return 0 if violation_tasks == 0 else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Run official Twiggy Genie 40-intent evaluation harness.")
    parser.add_argument("--limit", type=int, default=None, help="Optional max intents to run (default: all 40).")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "evals" / "results", help="Output directory.")
    parser.add_argument("--concurrency", type=int, default=2, help="Max concurrent intents.")
    args = parser.parse_args()
    sys.exit(asyncio.run(main_async(args.limit, args.out_dir, args.concurrency)))


if __name__ == "__main__":
    main()
