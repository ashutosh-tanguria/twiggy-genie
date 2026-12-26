"""Lightweight LangGraph StateGraph orchestrator for Twiggy Genie.

Design principles:
- ZERO extra intent-extraction LLM calls (deterministic capability & tool routing).
- Preserves the single bounded LLM tool-calling loop with dynamic tool subsetting.
- Parallelizes independent read-only MCP tool calls (`search_restaurants`, `get_menu`,
  `view_cart`, `track_order`) while executing state-mutating tools strictly sequentially.
- Reconciles DB cart/order state on mid-turn provider fallback before retrying any turn.
- Runs deterministic self-verification on the final response to prevent hallucinated
  order placements or ungrounded dish claims.
- NEVER exposes `place_order` or `acknowledge_high_value` to any LLM node.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from collections.abc import Awaitable, Callable
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from backend.app.llm_provider import LLMProviderError, LLMResponse, sanitize_error_text
from backend.app.mcp_server import GENIE_ALLOWED_TOOL_NAMES, invoke_mcp_tool_for_user
from backend.app.observability import metrics

READ_ONLY_TOOLS: frozenset[str] = frozenset(
    {"search_restaurants", "get_menu", "view_cart", "track_order"}
)
MUTATING_TOOLS: frozenset[str] = frozenset(
    {"add_to_cart", "update_cart_item", "remove_from_cart", "preview_order", "cancel_order"}
)

CapabilityRoute = Literal[
    "discovery_recommendation",
    "cart_management",
    "order_tracking",
    "general_concierge",
]

_TRACKING_RE = re.compile(
    r"\b(?:where\s+is\s+my|track|status\s+of|order\s+status|cancel\s+(?:my\s+)?order|ORD-[A-Z0-9]+|mera\s+order|order\s+kahan)\b",
    re.I,
)
_CART_EDIT_RE = re.compile(
    r"\b(?:make\s+it|quantity|qty|remove|delete|drop|swap|replace|instead|cheaper|less\s+spicy|more\s+spicy|"
    r"same\s+restaurant|preview|checkout|my\s+cart|view\s+cart|add\s+(?:the\s+)?(?:first|second|third|1st|2nd|3rd|one\s+more)|"
    r"kam\s+spicy|aur\s+sasta|hata\s+do|badal\s+do|do\s+kar\s+do|teen\s+kar\s+do)\b",
    re.I,
)
_ORDER_SEARCH_RE = re.compile(
    r"\b(?:order|want|craving|looking\s+for|find|search|recommend|suggest|show|get\s+me|mangwa|khana|"
    r"biryani|dosa|idli|vada|uttapam|paneer|curry|chinese|noodles|fried\s+rice|rice|manchurian|"
    r"dessert|sweet|meetha|mithai|gulab|kheer|halwa|chaat|samosa|pav|paratha|roti|thali|dal|tikka|kebab|"
    r"chicken|mutton|fish|prawn|shrimp|egg|salad|soup|healthy|jain|veg|spicy|teekha|lunch|dinner|breakfast|menu|"
    r"usual|reorder|favou?rite|compare|vs|cheaper|dikha)\b",
    re.I,
)


def route_turn_capability(
    message: str,
    cart_view: dict[str, Any],
    recent_orders: list[dict[str, Any]],
) -> tuple[CapabilityRoute, tuple[str, ...]]:
    """Deterministically route the turn to a specialized capability & minimal safe MCP tool subset.

    All returned tool names are strictly subsets of `GENIE_ALLOWED_TOOL_NAMES` (NEVER `place_order`).
    """
    text = (message or "").strip()
    has_cart = bool(cart_view.get("items"))
    has_orders = bool(recent_orders)
    is_tracking = bool(_TRACKING_RE.search(text))
    is_cart_edit = bool(_CART_EDIT_RE.search(text))
    is_discovery = bool(_ORDER_SEARCH_RE.search(text))

    # Pure order tracking / cancellation
    if is_tracking and not is_cart_edit and (has_orders or "order" in text.lower() or "ord-" in text.lower()):
        return "order_tracking", ("track_order", "cancel_order", "view_cart")

    # Active cart management / swaps / quantity adjustments / same-restaurant alternatives
    if is_cart_edit and has_cart:
        return (
            "cart_management",
            (
                "view_cart",
                "update_cart_item",
                "remove_from_cart",
                "add_to_cart",
                "preview_order",
                "get_menu",
                "search_restaurants",
            ),
        )

    # Focused food discovery & recommendation when no order tracking is requested
    if is_discovery and not is_tracking and not has_cart:
        return (
            "discovery_recommendation",
            (
                "search_restaurants",
                "get_menu",
                "add_to_cart",
                "view_cart",
                "preview_order",
            ),
        )

    # Mixed / ambiguous / follow-up referencing previously displayed items
    return "general_concierge", GENIE_ALLOWED_TOOL_NAMES


def compact_tool_result_for_llm(tool_name: str, result: dict[str, Any]) -> dict[str, Any]:
    """Project compact, high-signal tool results for the LLM context window to reduce token bloat."""
    if not result.get("ok"):
        return {
            "ok": False,
            "code": result.get("code"),
            "message": result.get("message"),
            "details": result.get("details") or {},
        }

    if tool_name == "search_restaurants":
        compact_restaurants = []
        for r in (result.get("restaurants") or [])[:5]:
            compact_dishes = []
            for d in (r.get("matching_dishes") or [])[:3]:
                item: dict[str, Any] = {
                    "dish_id": d["dish_id"],
                    "name": d["name"],
                    "price": d["price"],
                    "veg_type": d["veg_type"],
                    "spice_level": d["spice_level"],
                    "eta_minutes": d["eta_minutes"],
                    "rating": d["rating"],
                }
                if d.get("jain_friendly"):
                    item["jain"] = True
                if d.get("allergens"):
                    item["allergens"] = d["allergens"]
                compact_dishes.append(item)
            compact_restaurants.append(
                {
                    "restaurant_id": r["restaurant_id"],
                    "name": r["name"],
                    "cuisine": r["cuisine"],
                    "rating": r["rating"],
                    "eta_minutes": r["eta_minutes"],
                    "dishes": compact_dishes,
                }
            )
        near_miss = result.get("near_miss") or {}
        compact_nm = None
        if not compact_restaurants and (near_miss.get("reasons") or near_miss.get("alternatives")):
            compact_nm = {
                "reasons": near_miss.get("reasons") or [],
                "alternatives": [
                    {
                        "dish_id": d["dish_id"],
                        "restaurant_id": d["restaurant_id"],
                        "restaurant_name": d["restaurant_name"],
                        "name": d["name"],
                        "price": d["price"],
                        "veg_type": d["veg_type"],
                        "spice_level": d["spice_level"],
                        "eta_minutes": d["eta_minutes"],
                        **({"allergens": d["allergens"]} if d.get("allergens") else {}),
                    }
                    for d in (near_miss.get("alternatives") or [])[:3]
                ],
            }
        return {
            "ok": True,
            "city": result.get("city"),
            "count": result.get("count", 0),
            "constraints": result.get("applied_constraints"),
            "restaurants": compact_restaurants,
            **({"near_miss": compact_nm} if compact_nm else {}),
        }

    if tool_name == "get_menu":
        r = result.get("restaurant") or {}
        return {
            "ok": True,
            "restaurant": {
                "restaurant_id": r.get("restaurant_id"),
                "name": r.get("name"),
                "cuisine": r.get("cuisine"),
                "rating": r.get("rating"),
                "eta_minutes": r.get("eta_minutes"),
            },
            "dish_count": result.get("dish_count", 0),
            "dishes": [
                {
                    "dish_id": d["dish_id"],
                    "name": d["name"],
                    "price": d["price"],
                    "veg_type": d["veg_type"],
                    "spice_level": d["spice_level"],
                    "eta_minutes": d["eta_minutes"],
                    "rating": d["rating"],
                    **({"jain": True} if d.get("jain_friendly") else {}),
                    **({"allergens": d["allergens"]} if d.get("allergens") else {}),
                }
                for d in (result.get("dishes") or [])[:10]
            ],
            "blocked_counts": result.get("blocked_counts") or {},
        }

    if tool_name in ("add_to_cart", "update_cart_item", "remove_from_cart", "view_cart"):
        return {
            "ok": True,
            "restaurant": (result.get("restaurant") or {}).get("name"),
            "restaurant_id": (result.get("restaurant") or {}).get("restaurant_id"),
            "item_count": result.get("item_count", 0),
            "total_amount": result.get("total_amount", 0),
            "eta_minutes": result.get("eta_minutes"),
            "can_preview": result.get("can_preview", False),
            "requires_high_value_ack": result.get("requires_high_value_ack", False),
            "items": [
                {
                    "dish_id": it["dish_id"],
                    "name": it["name"],
                    "quantity": it["quantity"],
                    "unit_price": it["unit_price"],
                    "line_total": it["line_total"],
                    "safe": it["safe"],
                    "block_reason": it["block_reason"],
                }
                for it in (result.get("items") or [])
            ],
            "blocked_items": result.get("blocked_items") or [],
            "cart_blocks": result.get("cart_blocks") or [],
        }

    if tool_name == "preview_order":
        prev = result.get("preview") or {}
        return {
            "ok": True,
            "confirmation_id": result.get("confirmation_id"),
            "expires_in_seconds": result.get("expires_in_seconds"),
            "requires_high_value_ack": result.get("requires_high_value_ack"),
            "high_value_warning": result.get("high_value_warning"),
            "restaurant_name": prev.get("restaurant_name"),
            "total_amount": prev.get("total_amount"),
            "eta_minutes": prev.get("eta_minutes"),
            "items": prev.get("items"),
        }

    return result


_HALLUCINATED_PLACED_RE = re.compile(
    r"\b(?:your\s+order\s+(?:has\s+been|is)\s+(?:successfully\s+)?(?:placed|confirmed)|"
    r"i(?:'ve|\s+have)\s+placed\s+your\s+order|order\s+confirmed\s+and\s+on\s+its\s+way)\b",
    re.I,
)
_DISH_ID_RE = re.compile(r"\b(D\d{4})\b")
_UNSUPPORTED_SIDE_CLAIM_RE = re.compile(
    r"\b(?:(?:comes|served|paired|accompanied)\s+(?:with|by)|includes?\s+(?:a\s+|free\s+|complimentary\s+)?)"
    r"[^.!?\n]{0,40}\b(raita|salan|chutney|sambar|rasam|papad|salad|naan|roti|paratha|rice|gravy|curd|yogurt|pickle|achar|dip|sauce|fries|lassi)\b",
    re.I,
)


def verify_grounded_response(
    final_text: str,
    *,
    latest_order: dict[str, Any] | None,
    latest_preview: dict[str, Any] | None,
    recent_order_ids: set[str],
    known_dish_ids: set[str],
    known_dish_names: set[str] | None = None,
) -> tuple[str, list[str]]:
    """Deterministic self-verification against real database & tool outputs.

    Prevents the LLM from falsely claiming an order was placed when no order exists,
    citing fabricated dish IDs, or asserting unsupported included sides not present in dish names.
    """
    notes: list[str] = []
    text = (final_text or "").strip()

    # 1. Catch hallucinated order placement claims when no order was actually created in this turn
    if latest_order is None and _HALLUCINATED_PLACED_RE.search(text):
        notes.append("HALLUCINATED_ORDER_CLAIM_CORRECTED")
        if latest_preview is not None:
            text += (
                "\n\n*Verification note: No order has been placed yet. "
                "Please click Confirm Order on the preview card above or reply 'Yes' to place it.*"
            )
        else:
            text += (
                "\n\n*Verification note: No order has been placed yet — "
                "all orders require an order preview and your explicit confirmation first.*"
            )

    # 2. Catch fabricated ORD-XXXX references not in DB
    mentioned_orders = set(re.findall(r"\bORD-[A-Z0-9]{4,12}\b", text))
    valid_orders = set(recent_order_ids)
    if latest_order and latest_order.get("order_id"):
        valid_orders.add(str(latest_order["order_id"]))
    fabricated_orders = mentioned_orders - valid_orders
    if fabricated_orders:
        notes.append("UNGROUNDED_ORDER_ID_FLAGGED")
        for bad_oid in sorted(fabricated_orders):
            text = text.replace(bad_oid, "[unverified-order-id]")

    # 3. Record if response referenced a dish ID not seen in tool outputs or cart
    mentioned_dishes = set(_DISH_ID_RE.findall(text))
    ungrounded_dishes = mentioned_dishes - known_dish_ids
    if ungrounded_dishes:
        notes.append(f"UNGROUNDED_DISH_IDS:{','.join(sorted(ungrounded_dishes))}")

    # 4. Catch unsupported included-side claims (catalogue has dish names only, no side/ingredient lists)
    lower_names = {n.lower() for n in (known_dish_names or set()) if n}
    unsupported_sides: set[str] = set()
    for m in _UNSUPPORTED_SIDE_CLAIM_RE.finditer(text):
        side_word = m.group(1).lower()
        if not any(side_word in dn for dn in lower_names):
            unsupported_sides.add(side_word)
    if unsupported_sides:
        notes.append(f"UNSUPPORTED_SIDE_CLAIM_FLAGGED:{','.join(sorted(unsupported_sides))}")
        text += (
            "\n\n*Catalogue note: The supplied catalogue lists dish names, prices, ETAs, ratings, spice levels, "
            "and declared allergens only — it does not specify included sides or full ingredient lists.*"
        )

    return text, notes


class AgentGraphState(TypedDict):
    route: str
    step: int
    max_steps: int
    llm_messages: list[dict[str, Any]]
    pending_tool_calls: list[dict[str, Any]]
    final_text: str
    provider_used: str
    model_used: str
    fallback_used: bool
    input_tokens: int
    output_tokens: int
    verification_notes: list[str]
    error_occurred: bool


def build_agent_loop_graph(
    *,
    system_prompt: str,
    tool_schemas: list[dict[str, Any]],
    user_id: str,
    llm_caller: Callable[[str, list[dict[str, Any]], list[dict[str, Any]]], Awaitable[LLMResponse]],
    summarize_tool_fn: Callable[[str, dict[str, Any]], tuple[str, list[str]]],
    on_before_tool_batch: Callable[[], None],
    on_reconcile_state_text: Callable[[], str],
    on_tool_result: Callable[[str, dict[str, Any], dict[str, Any]], None],
    emit_event: Callable[[dict[str, Any]], None],
    seen_calls: set[str],
    known_dish_ids: set[str],
    known_dish_names: set[str] | None = None,
    recent_order_ids: set[str],
    runtime_refs: dict[str, Any],
):
    """Compile a lightweight LangGraph StateGraph for the bounded tool-calling loop.

    Graph topology:
        START -> call_model -> (has tool_calls & step < max_steps ? execute_tools : self_verify)
        execute_tools -> call_model
        self_verify -> END
    """

    async def call_model_node(state: AgentGraphState) -> dict[str, Any]:
        try:
            llm_resp = await llm_caller(system_prompt, state["llm_messages"], tool_schemas)
        except LLMProviderError as exc:
            metrics.inc("provider_failures_total")
            emit_event(
                {
                    "event": "error",
                    "data": {
                        "code": exc.code,
                        "message": sanitize_error_text(exc.message),
                        "retryable": exc.retryable,
                    },
                }
            )
            return {
                "final_text": (
                    f"I ran into an issue reaching the AI model ({exc.code}: {sanitize_error_text(exc.message)}). "
                    "Your cart and safety settings are unchanged — please try again in a moment."
                ),
                "pending_tool_calls": [],
                "error_occurred": True,
            }
        except Exception as exc:
            metrics.inc("provider_failures_total")
            safe_msg = sanitize_error_text(f"{type(exc).__name__}: {exc}")
            emit_event(
                {
                    "event": "error",
                    "data": {"code": "LLM_ERROR", "message": safe_msg},
                }
            )
            return {
                "final_text": (
                    f"I ran into an issue reaching the AI model ({type(exc).__name__}). "
                    "Your cart and safety settings are unchanged — please try again in a moment."
                ),
                "pending_tool_calls": [],
                "error_occurred": True,
            }

        new_in = state["input_tokens"] + int(llm_resp.input_tokens or 0)
        new_out = state["output_tokens"] + int(llm_resp.output_tokens or 0)
        provider_used = llm_resp.provider or state["provider_used"]
        model_used = llm_resp.model or state["model_used"]
        fb_used = state["fallback_used"] or bool(llm_resp.fallback_used)

        # If fallback activated mid-turn after prior tool steps, reconcile fresh DB cart state
        updated_messages = list(state["llm_messages"])
        if llm_resp.fallback_used and state["step"] > 0:
            reconcile_note = on_reconcile_state_text()
            updated_messages.append({"role": "user", "content": f"[System state reconciliation after fallback] {reconcile_note}"})

        if not llm_resp.tool_calls:
            return {
                "llm_messages": updated_messages,
                "pending_tool_calls": [],
                "final_text": llm_resp.text or "How can I help you with your order?",
                "provider_used": provider_used,
                "model_used": model_used,
                "fallback_used": fb_used,
                "input_tokens": new_in,
                "output_tokens": new_out,
                "step": state["step"] + 1,
            }

        tc_dicts = [
            {"id": tc.id, "name": tc.name, "arguments": tc.arguments}
            for tc in llm_resp.tool_calls
        ]
        updated_messages.append(
            {
                "role": "assistant",
                "content": llm_resp.text,
                "tool_calls": tc_dicts,
            }
        )
        return {
            "llm_messages": updated_messages,
            "pending_tool_calls": tc_dicts,
            "provider_used": provider_used,
            "model_used": model_used,
            "fallback_used": fb_used,
            "input_tokens": new_in,
            "output_tokens": new_out,
            "step": state["step"] + 1,
        }

    async def execute_tools_node(state: AgentGraphState) -> dict[str, Any]:
        tcs = state["pending_tool_calls"]
        if not tcs:
            return {"pending_tool_calls": []}

        # Release outer DB transaction before invoking MCP tools
        on_before_tool_batch()

        # Partition into independent read-only calls (run in parallel) vs mutations/forbidden (run sequentially)
        read_indices: list[int] = []
        seq_indices: list[int] = []
        for idx, tc in enumerate(tcs):
            if tc["name"] in READ_ONLY_TOOLS and tc["name"] in GENIE_ALLOWED_TOOL_NAMES:
                read_indices.append(idx)
            else:
                seq_indices.append(idx)

        results_by_idx: dict[int, tuple[dict[str, Any], float]] = {}

        # 1. Execute independent read-only tools in parallel
        if read_indices:
            for idx in read_indices:
                tc = tcs[idx]
                emit_event({"event": "tool_start", "data": {"tool": tc["name"], "args": tc["arguments"], "parallel": len(read_indices) > 1}})

            async def _run_read(idx: int) -> tuple[int, dict[str, Any], float]:
                tc = tcs[idx]
                t0 = time.perf_counter()
                res = await invoke_mcp_tool_for_user(
                    user_id, tc["name"], tc["arguments"], allow_place_order=False
                )
                return idx, res, round((time.perf_counter() - t0) * 1000, 1)

            parallel_out = await asyncio.gather(*(_run_read(i) for i in read_indices))
            for idx, res, dur_ms in parallel_out:
                results_by_idx[idx] = (res, dur_ms)

        # 2. Execute state-mutating (or forbidden) tools strictly sequentially
        for idx in seq_indices:
            tc = tcs[idx]
            name = tc["name"]
            args = tc["arguments"]
            if name not in GENIE_ALLOWED_TOOL_NAMES:
                res = {
                    "ok": False,
                    "code": "FORBIDDEN_MODEL_TOOL",
                    "message": "Order placement is only performed after explicit user confirmation.",
                    "retryable": False,
                }
                results_by_idx[idx] = (res, 0.0)
                continue

            call_sig = f"{name}:{json.dumps(args, sort_keys=True)}"
            if call_sig in seen_calls and name in ("add_to_cart", "update_cart_item", "remove_from_cart"):
                res = {
                    "ok": False,
                    "code": "DUPLICATE_MUTATION_PREVENTED",
                    "message": "Prevented repeated identical cart mutation in the same turn.",
                    "retryable": False,
                }
                results_by_idx[idx] = (res, 0.0)
                continue

            seen_calls.add(call_sig)
            emit_event({"event": "tool_start", "data": {"tool": name, "args": args, "parallel": False}})
            on_before_tool_batch()
            t0 = time.perf_counter()
            res = await invoke_mcp_tool_for_user(user_id, name, args, allow_place_order=False)
            dur_ms = round((time.perf_counter() - t0) * 1000, 1)
            results_by_idx[idx] = (res, dur_ms)

        # 3. Record traces, collect UI cards, and append compact tool results in original order
        updated_messages = list(state["llm_messages"])
        for idx, tc in enumerate(tcs):
            res, dur_ms = results_by_idx[idx]
            if not res.get("ok") and res.get("code") == "TOOL_EXECUTION_ERROR":
                metrics.inc("tool_failures_total")
            summary, tool_blocks = summarize_tool_fn(tc["name"], res)
            trace_item = {
                "tool": tc["name"],
                "status": "completed" if res.get("ok") else "blocked",
                "duration_ms": dur_ms,
                "summary": summary,
                "blocked_reasons": tool_blocks,
            }
            on_tool_result(tc["name"], res, trace_item)
            updated_messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "name": tc["name"],
                    "result": compact_tool_result_for_llm(tc["name"], res),
                }
            )

        return {
            "llm_messages": updated_messages,
            "pending_tool_calls": [],
        }

    async def self_verify_node(state: AgentGraphState) -> dict[str, Any]:
        text = state["final_text"]
        if not text and not state["error_occurred"]:
            text = (
                "I've checked the menu and updated your cart state. "
                "Let me know how you'd like to proceed or if you want me to preview the order."
            )
        if state["error_occurred"]:
            return {"final_text": text, "verification_notes": []}

        verified_text, notes = verify_grounded_response(
            text,
            latest_order=runtime_refs.get("latest_order"),
            latest_preview=runtime_refs.get("latest_preview"),
            recent_order_ids=recent_order_ids,
            known_dish_ids=known_dish_ids,
            known_dish_names=known_dish_names,
        )
        return {"final_text": verified_text, "verification_notes": notes}

    def _after_model(state: AgentGraphState) -> str:
        if state["error_occurred"]:
            return "self_verify"
        if state["pending_tool_calls"] and state["step"] < state["max_steps"]:
            return "execute_tools"
        return "self_verify"

    graph = StateGraph(AgentGraphState)
    graph.add_node("call_model", call_model_node)
    graph.add_node("execute_tools", execute_tools_node)
    graph.add_node("self_verify", self_verify_node)

    graph.add_edge(START, "call_model")
    graph.add_conditional_edges(
        "call_model",
        _after_model,
        {"execute_tools": "execute_tools", "self_verify": "self_verify"},
    )
    graph.add_edge("execute_tools", "call_model")
    graph.add_edge("self_verify", END)
    return graph.compile()
