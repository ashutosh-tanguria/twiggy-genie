"""Genie Express — conservative deterministic fast paths for unambiguous requests.

Design invariants:
- NEVER uses fragile substring matching for authorization (order approval stays exclusively
  in the strict Yes Gate `classify_yes_gate_message`).
- Triggers ONLY on narrow, anchored, unambiguous read/status/planning requests with zero
  conflicting clauses (e.g. "view my cart", "track ORD-XXXX", "show my profile",
  "show my order history", explicit "plan dinner for 4 under 1000").
- Any natural-language ambiguity immediately returns None and falls back to the LangGraph LLM agent.
- All returned data comes directly from the exact same PostgreSQL commerce/policy/optimizer services.
"""

from __future__ import annotations

import re
import time
from typing import Any

from sqlalchemy.orm import Session

from backend.app.commerce import build_cart_view, list_orders_service, track_order_service
from backend.app.models import User
from backend.app.optimizer import optimize_meal_plans_service, parse_meal_plan_text
from backend.app.policies import ALLERGEN_DISCLAIMER
from backend.app.preferences import compute_user_preferences

# Strict anchored patterns — reject compound/ambiguous sentences!
_VIEW_CART_RE = re.compile(
    r"^(?:view|show|check|open|what(?:'s|\s+is)\s+in)\s+(?:my\s+)?cart\s*[.?!]*$"
    r"|^(?:my\s+cart|cart\s+status|mera\s+cart(?:\s+dikha(?:o)?)?)\s*[.?!]*$",
    re.I,
)

_SHOW_PROFILE_RE = re.compile(
    r"^(?:show|view|what\s+(?:is|are))\s+(?:my\s+)?(?:profile|diet(?:ary)?(?:\s+(?:profile|rules|settings))?|allergies|safety\s+(?:rules|settings)|constraints)\s*[.?!]*$"
    r"|^(?:my\s+(?:profile|allergies|diet(?:ary)?(?:\s+(?:profile|rules|settings))?|safety\s+(?:rules|settings)|constraints))\s*[.?!]*$",
    re.I,
)

_ORDER_HISTORY_RE = re.compile(
    r"^(?:show|view|list)\s+(?:my\s+)?(?:order\s+history|past\s+orders|recent\s+orders|orders)\s*[.?!]*$"
    r"|^(?:my\s+orders|order\s+history|past\s+orders)\s*[.?!]*$",
    re.I,
)

_TRACK_EXPLICIT_RE = re.compile(
    r"^(?:track|status\s+of|where\s+is)\s+(?:my\s+)?(?:order\s+)?(ORD-[A-Z0-9]{4,12})\s*[.?!]*$",
    re.I,
)

_TRACK_LATEST_RE = re.compile(
    r"^(?:where\s+is\s+my\s+order|track\s+(?:my\s+)?(?:latest\s+|current\s+)?order|order\s+status|mera\s+order\s+kahan\s+hai)\s*[.?!]*$",
    re.I,
)

_SHOW_USUAL_RE = re.compile(
    r"^(?:(?:bhai\s+)?(?:mera\s+)?usual(?:\s+order)?\s+dikha(?:o)?|show\s+my\s+usual|what(?:'s|\s+is)\s+my\s+usual|my\s+usual)\s*[.?!]*$",
    re.I,
)

_MEAL_PLAN_TRIGGER_RE = re.compile(
    r"\b(?:plan\s+(?:a\s+)?(?:complete\s+)?(?:meal|dinner|lunch|breakfast|feast|combo)|"
    r"build\s+(?:a\s+)?(?:complete\s+)?(?:meal|combo|dinner|lunch|breakfast)|"
    r"smart\s+combo|meal\s+plan\s+for|"
    r"(?:dinner|lunch|breakfast|meal)\s+for\s+(?:two|three|four|five|six|[2-6]|do|teen|char))\b",
    re.I,
)

# Reject fast path for meal planning if user is referencing an existing cart edit, negation, or single specific dish name
_MEAL_PLAN_DISQUALIFY_RE = re.compile(
    r"\b(?:remove|cancel|replace|instead|swap|cheaper\s+version|compare|vs|biryani\s+for\s+two|curry\s+for\s+two|dosa\s+for\s+two)\b",
    re.I,
)


def try_express_fast_path(
    db: Session,
    user: User,
    message: str,
    *,
    cart_view: dict[str, Any],
    recent_orders: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Attempt a conservative deterministic fast path. Returns None to fall through to the LLM agent."""
    text = (message or "").strip()
    if not text or len(text) > 240:
        return None

    # 1. View Cart (0 LLM calls)
    if _VIEW_CART_RE.match(text):
        t0 = time.perf_counter()
        fresh_cart = build_cart_view(db, user)
        dur = round((time.perf_counter() - t0) * 1000, 1)
        if not fresh_cart["items"]:
            reply = (
                f"Your cart is currently empty. Active SafeCart policy: **{fresh_cart['active_constraints']['diet']}**, "
                f"budget **₹{fresh_cart['active_constraints']['effective_budget']}**, city **{fresh_cart['active_constraints']['city']}**."
            )
        else:
            lines = [f"- **{it['quantity']}× {it['name']}** — ₹{it['line_total']}" for it in fresh_cart["items"]]
            rest_name = (fresh_cart.get("restaurant") or {}).get("name", "your restaurant")
            eta = fresh_cart.get("eta_minutes")
            reply = (
                f"Here is your live cart from **{rest_name}**:\n"
                + "\n".join(lines)
                + f"\n\n**Server-verified total:** ₹{fresh_cart['total_amount']}"
                + (f" · **Simulated ETA:** ~{eta} min" if eta else "")
                + ("\n\nReady to preview whenever you'd like!" if fresh_cart.get("can_preview") else "")
            )
        return {
            "route": "express_view_cart",
            "reply": reply,
            "tool_trace": [
                {
                    "tool": "view_cart",
                    "status": "completed",
                    "duration_ms": dur,
                    "summary": f"Cart has {fresh_cart['item_count']} item(s), total ₹{fresh_cart['total_amount']} (Genie Express)",
                    "blocked_reasons": [b["code"] for b in fresh_cart.get("cart_blocks") or []],
                }
            ],
            "cart": fresh_cart,
        }

    # 2. Display Active Profile & Safety Policy (0 LLM calls)
    if _SHOW_PROFILE_RE.match(text):
        p = user.profile
        ac = cart_view["active_constraints"]
        allergens_str = ", ".join(ac["excluded_allergens"]) if ac["excluded_allergens"] else "None declared"
        max_eta_val = ac.get("max_eta_minutes")
        eta_str = f"{max_eta_val} min" if max_eta_val else "None set"
        reply = (
            f"**Your Active SafeCart Profile ({p.city})**\n"
            f"- **Diet:** {ac['diet']} (profile default: {p.diet})\n"
            f"- **Excluded Allergens:** {allergens_str}\n"
            f"- **Active Budget:** ₹{ac['effective_budget']} (profile default: ₹{ac['profile_budget']})\n"
            f"- **Delivery Address:** {p.address}\n"
            f"- **Max ETA Limit:** {eta_str}\n\n"
            "You can adjust permanent dietary or delivery settings anytime in **Profile & Safety**."
        )
        return {
            "route": "express_profile",
            "reply": reply,
            "tool_trace": [
                {
                    "tool": "view_cart",
                    "status": "completed",
                    "duration_ms": 1.0,
                    "summary": f"Loaded authoritative profile & active constraints for {p.city} (Genie Express)",
                    "blocked_reasons": [],
                }
            ],
        }

    # 3. Track Specific Order ID or Latest Active Order (0 LLM calls)
    m_track = _TRACK_EXPLICIT_RE.match(text)
    if m_track or _TRACK_LATEST_RE.match(text):
        target_id = m_track.group(1).upper() if m_track else (recent_orders[0]["order_id"] if recent_orders else None)
        if not target_id:
            return {
                "route": "express_track_order",
                "reply": "You don't have any placed orders to track yet. Ask me for food recommendations whenever you're ready!",
                "tool_trace": [],
            }
        t0 = time.perf_counter()
        res = track_order_service(db, user, target_id)
        dur = round((time.perf_counter() - t0) * 1000, 1)
        if not res.get("ok"):
            return {
                "route": "express_track_order",
                "reply": res.get("message", f"Order {target_id} was not found."),
                "tool_trace": [
                    {
                        "tool": "track_order",
                        "status": "blocked",
                        "duration_ms": dur,
                        "summary": res.get("message", "Order not found"),
                        "blocked_reasons": [str(res.get("code") or "NOT_FOUND")],
                    }
                ],
            }
        order = res["order"]
        cancel_hint = (
            " You can still cancel it before it reaches **PREPARING**."
            if order.get("cancellable")
            else ""
        )
        reply = (
            f"Order **{order['order_id']}** from **{order['restaurant_name']}** is currently "
            f"**{order['status'].replace('_', ' ')}** (Total: **₹{order['total_amount']}**, "
            f"catalogue ETA ~{order['catalogue_eta_minutes']} min).{cancel_hint}"
        )
        return {
            "route": "express_track_order",
            "reply": reply,
            "order": order,
            "tool_trace": [
                {
                    "tool": "track_order",
                    "status": "completed",
                    "duration_ms": dur,
                    "summary": f"Order {order['order_id']} status: {order['status']} (Genie Express)",
                    "blocked_reasons": [],
                }
            ],
        }

    # 4. Order History (0 LLM calls)
    if _ORDER_HISTORY_RE.match(text):
        t0 = time.perf_counter()
        orders = list_orders_service(db, user)["orders"]
        dur = round((time.perf_counter() - t0) * 1000, 1)
        if not orders:
            reply = "You haven't placed any orders yet. Tell me what you're craving and I'll find safe options!"
        else:
            lines = [
                f"- **{o['order_id']}** · {o['restaurant_name']} · **₹{o['total_amount']}** · `{o['status']}`"
                for o in orders[:6]
            ]
            reply = f"Here are your **{min(len(orders), 6)}** most recent order(s):\n" + "\n".join(lines)
        return {
            "route": "express_order_history",
            "reply": reply,
            "order": orders[0] if orders else None,
            "tool_trace": [
                {
                    "tool": "track_order",
                    "status": "completed",
                    "duration_ms": dur,
                    "summary": f"Retrieved {len(orders)} order(s) from PostgreSQL (Genie Express)",
                    "blocked_reasons": [],
                }
            ],
        }

    # 5. "Show my usual" / "Bhai mera usual order dikha" (0 LLM calls when history exists)
    if _SHOW_USUAL_RE.match(text):
        t0 = time.perf_counter()
        prefs = compute_user_preferences(db, user)
        dur = round((time.perf_counter() - t0) * 1000, 1)
        if not prefs.get("personalization_enabled", True):
            return {
                "route": "express_usual",
                "reply": (
                    "Personalization is currently paused in your **Profile & Safety** settings. "
                    "Re-enable it anytime to get safe usual recommendations, or tell me what you feel like eating today!"
                ),
                "tool_trace": [],
            }
        if not prefs.get("has_history"):
            return {
                "route": "express_usual",
                "reply": (
                    "I don't have any past orders saved for you yet! Once you place an order, I'll remember your "
                    "favourite dishes and typical spend (always re-checking your current diet, allergies, and budget)."
                ),
                "tool_trace": [],
            }
        safe_usuals = prefs.get("reorder_suggestions") or []
        if not safe_usuals:
            return {
                "route": "express_usual",
                "reply": (
                    "I checked your past favourites against your **current** city, diet, allergen, and budget rules, "
                    "and none of your earlier dishes currently qualify. Tell me what cuisine you'd like and I'll find safe fresh picks!"
                ),
                "tool_trace": [],
            }
        lines = [
            f"{i + 1}. **{d['name']}** (`{d['dish_id']}`) at **{d['restaurant_name']}** — ₹{d['price']} · ~{d['eta_minutes']} min (ordered {d.get('times_ordered', 1)}×)"
            for i, d in enumerate(safe_usuals[:3])
        ]
        reply = (
            f"Here are your verified-safe usual picks in **{user.profile.city}** "
            f"(typical spend ~₹{prefs.get('typical_spend_inr') or '—'}):\n"
            + "\n".join(lines)
            + "\n\nClick **Add to Cart** on any card below or reply *\"add the first one\"* — I'll always preview before placing."
        )
        return {
            "route": "express_usual",
            "reply": reply,
            "dishes": safe_usuals[:3],
            "allergen_note": ALLERGEN_DISCLAIMER,
            "tool_trace": [
                {
                    "tool": "preference_memory",
                    "status": "completed",
                    "duration_ms": dur,
                    "summary": f"Revalidated {len(safe_usuals)} usual dish(es) against live SafeCart policy (Genie Express)",
                    "blocked_reasons": [],
                }
            ],
        }

    # 6. Explicit Meal Planning / Smart Combo Builder (deterministic combinatorial solver — 0 LLM math errors!)
    if _MEAL_PLAN_TRIGGER_RE.search(text) and not _MEAL_PLAN_DISQUALIFY_RE.search(text):
        t0 = time.perf_counter()
        ac = cart_view["active_constraints"]
        parsed = parse_meal_plan_text(text, ac["diet"], ac["excluded_allergens"])
        opt = optimize_meal_plans_service(
            db,
            user,
            mode=parsed["mode"],
            budget=parsed["budget"],
            diners_count=parsed["diners_count"],
            diners=[
                {"label": d.label, "diet": d.diet, "allergens": d.allergens}
                for d in parsed["diners"]
            ],
            cuisine=parsed["cuisine"],
            include_starter=parsed["include_starter"],
            include_dessert=parsed["include_dessert"],
            shared_dishes=parsed["shared_dishes"],
        )
        dur = round((time.perf_counter() - t0) * 1000, 1)
        plans = opt.get("plans") or []
        if plans:
            lines = [
                f"**Option {idx + 1} · {p['restaurant']['name']}** ({p['restaurant']['cuisine']}, ₹{p['total_amount']} / ₹{p['budget_limit']}, ~{p['eta_minutes']} min)\n"
                + ", ".join(f"{it['quantity']}× {it['name']} (₹{it['line_total']})" for it in p["items"])
                + f"\n*{p['reason']}*"
                for idx, p in enumerate(plans)
            ]
            budget_note = ""
            if parsed["budget"] and parsed["budget"] > opt["budget_limit"]:
                budget_note = (
                    f"\n\n*Note: Your active SafeCart budget cap is ₹{opt['budget_limit']} (requested ₹{parsed['budget']}). "
                    f"Plans below respect your active ₹{opt['budget_limit']} cap — you can raise your budget ceiling in the cart if needed.*"
                )
            reply = (
                f"I built **{len(plans)}** constraint-verified **{opt['mode_label']}** plan(s) for "
                f"**{opt['diners_count']} diner{'s' if opt['diners_count'] > 1 else ''}** in **{opt['city']}** "
                f"(same-restaurant for realistic ETA & atomic SafeCart validation):\n\n"
                + "\n\n".join(lines)
                + budget_note
                + "\n\nReview or customize any card below and click **Apply Plan to Cart** — nothing is ordered until you preview and confirm."
            )
            return {
                "route": "meal_planning",
                "reply": reply,
                "meal_plans": plans,
                "allergen_note": ALLERGEN_DISCLAIMER,
                "tool_trace": [
                    {
                        "tool": "genie_optimizer",
                        "status": "completed",
                        "duration_ms": dur,
                        "summary": f"Solved {len(plans)} safe {opt['mode_label']} plan(s) for {opt['diners_count']} diner(s) <= ₹{opt['budget_limit']}",
                        "blocked_reasons": [],
                    }
                ],
            }

        # No feasible meal plan — surface What-If counterfactual alternatives!
        what_if = opt.get("what_if") or {}
        wi_options = what_if.get("options") or []
        reply = (
            f"No single-restaurant meal plan matched all constraints for **{opt['diners_count']} diner(s)** "
            f"within your active **₹{opt['budget_limit']}** budget in **{opt['city']}** without violating your "
            f"**{ac['diet']}** / allergen rules."
        )
        if wi_options:
            reply += "\n\nHere are the smallest safe adjustments you can authorize below:"
        return {
            "route": "what_if_alternatives",
            "reply": reply,
            "what_if": what_if,
            "blocked_reasons": ["BUDGET_EXCEEDED" if any(o["relaxation_type"] == "BUDGET_RELAX" for o in wi_options) else "NOT_FOUND"],
            "allergen_note": ALLERGEN_DISCLAIMER,
            "tool_trace": [
                {
                    "tool": "genie_what_if",
                    "status": "blocked",
                    "duration_ms": dur,
                    "summary": f"0 exact meal plans; generated {len(wi_options)} safe What-If counterfactual(s)",
                    "blocked_reasons": ["NO_FEASIBLE_MEAL_PLAN"],
                }
            ],
        }

    return None
