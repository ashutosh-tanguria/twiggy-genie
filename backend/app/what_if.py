"""Genie What-If Engine — deterministic counterfactual recommendation solver.

Core safety invariants:
- NEVER relaxes permanent dietary requirements (veg/jain/eggetarian), excluded allergens,
  city boundaries, restaurant availability, or authentication boundaries.
- Computes actual minimal or near-minimal relaxations ONLY for user-adjustable soft/budget/
  ETA/cuisine/spice/quantity constraints using real catalogue data.
- Never silently applies any relaxation — returns compact interactive What-If options with
  explicit user-authorized action payloads (max 3 diverse options).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from backend.app.cache import CachedDishRecord, CachedRestaurantRecord
from backend.app.commerce import (
    _CUISINE_ALIASES,
    _get_or_create_cart,
    _load_city_catalogue,
    _query_match_score,
    _safe_dish_summary,
)
from backend.app.models import User
from backend.app.policies import (
    ALLERGEN_DISCLAIMER,
    check_dish_safety,
    check_restaurant_available,
    compute_effective_policy,
    compute_eta_minutes,
    normalize_allergen_token,
)
from backend.app.schemas import normalize_diet


def compute_what_if_alternatives(
    db: Session,
    user: User,
    *,
    query: str | None = None,
    cuisine: str | None = None,
    diet: str | None = None,
    exclude_allergens: list[str] | None = None,
    max_price: int | None = None,
    max_total: int | None = None,
    max_eta_minutes: int | None = None,
    min_spice_level: int | None = None,
    max_spice_level: int | None = None,
    quantity: int = 1,
    max_options: int = 3,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Compute up to 3 minimal, actionable, strictly safety-compliant counterfactual alternatives."""
    profile = user.profile
    cart = _get_or_create_cart(db, user)

    norm_diet = normalize_diet(diet) if diet and diet.strip() else None
    norm_ex = [n for raw in (exclude_allergens or []) if (n := normalize_allergen_token(raw))]
    filter_budget_cap = max_total if max_total is not None else max_price

    policy = compute_effective_policy(
        profile,
        cart,
        filter_diet=norm_diet,
        filter_allergens=norm_ex,
        filter_max_budget=filter_budget_cap,
        filter_max_eta=max_eta_minutes,
    )

    qty = max(1, min(int(quantity or 1), 50))
    current_cart_total = sum(ci.dish.price * ci.quantity for ci in cart.items if ci.dish is not None)
    remaining_budget = max(0, policy.effective_budget - current_cart_total) if cart.items else policy.effective_budget
    active_budget_cap = remaining_budget if cart.items else policy.effective_budget
    if max_price is not None and max_price > 0:
        active_budget_cap = min(active_budget_cap, max_price * qty)

    cuisine_raw = cuisine.strip().lower() if cuisine and cuisine.strip() else None
    cuisine_norm = _CUISINE_ALIASES.get(cuisine_raw, cuisine_raw) if cuisine_raw else None

    restaurants = _load_city_catalogue(db, profile.city)

    # Buckets of strictly diet + allergen + city + open SAFE candidates violating exactly ONE relaxable constraint
    eta_candidates: list[tuple[int, int, float, str, CachedRestaurantRecord, CachedDishRecord]] = []
    budget_candidates: list[tuple[int, int, float, str, CachedRestaurantRecord, CachedDishRecord]] = []
    qty_candidates: list[tuple[int, int, float, str, CachedRestaurantRecord, CachedDishRecord]] = []
    spice_candidates: list[tuple[int, int, float, str, CachedRestaurantRecord, CachedDishRecord]] = []
    cuisine_candidates: list[tuple[int, float, int, str, CachedRestaurantRecord, CachedDishRecord]] = []
    combined_candidates: list[tuple[int, int, float, str, CachedRestaurantRecord, CachedDishRecord]] = []

    blocking_counts: dict[str, int] = {}

    for rest in restaurants:
        avail_err = check_restaurant_available(rest, profile.city, now_utc)
        if avail_err is not None:
            blocking_counts[avail_err["code"]] = blocking_counts.get(avail_err["code"], 0) + 1
            continue

        cuisine_matches = (not cuisine_norm) or (cuisine_norm in rest.cuisine.lower())

        for dish in rest.dishes:
            # NON-NEGOTIABLE: diet, jain, and allergens are NEVER relaxed!
            safety_err = check_dish_safety(dish, policy)
            if safety_err is not None:
                blocking_counts[safety_err["code"]] = blocking_counts.get(safety_err["code"], 0) + 1
                continue

            q_score = _query_match_score(query, dish, rest)
            _, _, eta = compute_eta_minutes(profile, rest, dish.prep_minutes)
            line_total = int(dish.price) * qty

            over_budget = line_total > active_budget_cap
            over_eta = policy.max_eta_minutes is not None and eta > policy.max_eta_minutes
            spice_mismatch = (
                (min_spice_level is not None and dish.spice_level < min_spice_level)
                or (max_spice_level is not None and dish.spice_level > max_spice_level)
            )

            # 1. Exact query & cuisine match, only ETA exceeded
            if cuisine_matches and q_score != 99 and not spice_mismatch and not over_budget and over_eta:
                eta_candidates.append((eta, line_total, -dish.rating, dish.id, rest, dish))
                blocking_counts["ETA_EXCEEDED"] = blocking_counts.get("ETA_EXCEEDED", 0) + 1
                continue

            # 2. Exact query & cuisine match, only budget exceeded (and maybe smaller qty fits!)
            if cuisine_matches and q_score != 99 and not spice_mismatch and over_budget and not over_eta:
                budget_candidates.append((line_total, eta, -dish.rating, dish.id, rest, dish))
                blocking_counts["BUDGET_EXCEEDED"] = blocking_counts.get("BUDGET_EXCEEDED", 0) + 1
                if qty > 1 and dish.price <= active_budget_cap:
                    max_fit_qty = min(qty - 1, active_budget_cap // max(1, dish.price))
                    if max_fit_qty >= 1:
                        qty_candidates.append((-max_fit_qty, dish.price * max_fit_qty, -dish.rating, dish.id, rest, dish))
                continue

            # 3. Exact query & cuisine match, only spice preference mismatched
            if cuisine_matches and q_score != 99 and spice_mismatch and not over_budget and not over_eta:
                target_spice = min_spice_level if min_spice_level is not None else (max_spice_level or 2)
                spice_gap = abs(dish.spice_level - target_spice)
                spice_candidates.append((spice_gap, eta, -dish.rating, dish.id, rest, dish))
                blocking_counts["SPICE_LEVEL_FILTERED"] = blocking_counts.get("SPICE_LEVEL_FILTERED", 0) + 1
                continue

            # 4. Different cuisine or dish within existing budget & ETA
            if (not cuisine_matches or q_score == 99) and not over_budget and not over_eta:
                cuisine_candidates.append((eta, -rest.rating, dish.price, dish.id, rest, dish))
            # 5. Strictly safe open dish in city when BOTH query/cuisine AND budget/ETA miss
            elif (not cuisine_matches or q_score == 99) and (over_budget or over_eta):
                combined_candidates.append((line_total, eta, -dish.rating, dish.id, rest, dish))

    options: list[dict[str, Any]] = []
    seen_types: set[str] = set()

    # Priority 1: Minimal ETA relaxation
    if eta_candidates and len(options) < max_options:
        eta_candidates.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
        best_eta, _tot, _, _, best_r, best_d = eta_candidates[0]
        delta_eta = best_eta - int(policy.max_eta_minutes or 0)
        sample_dishes = [
            _safe_dish_summary(d, r, profile, excluded_allergens=policy.excluded_allergens)
            for _, _, _, _, r, d in eta_candidates[:2]
        ]
        options.append(
            {
                "id": f"whatif_eta_{best_eta}",
                "relaxation_type": "ETA_RELAX",
                "title": f"Accept {best_eta}-min delivery (+{delta_eta} min)",
                "explanation": (
                    f"You can keep your current ₹{policy.effective_budget} budget if you accept an additional "
                    f"{delta_eta} minutes of estimated delivery (~{best_eta} min total for {best_d.name} at {best_r.name}, ₹{best_d.price * qty})."
                ),
                "delta_label": f"+{delta_eta} min ETA",
                "adjustment_magnitude": delta_eta,
                "new_eta_minutes": best_eta,
                "dishes": sample_dishes,
                "action": {
                    "type": "accept_eta_and_add",
                    "max_eta_minutes": best_eta,
                    "dish_id": best_d.id,
                    "quantity": qty,
                    "label": f"Accept {best_eta}-min delivery",
                },
                "requires_user_authorization": True,
            }
        )
        seen_types.add("ETA_RELAX")

    # Priority 2: Minimal Budget increase
    if budget_candidates and len(options) < max_options:
        budget_candidates.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
        best_total, best_eta, _, _, best_r, best_d = budget_candidates[0]
        needed_budget = current_cart_total + best_total if cart.items else best_total
        delta_inr = max(1, needed_budget - policy.effective_budget)
        sample_dishes = [
            _safe_dish_summary(d, r, profile, excluded_allergens=policy.excluded_allergens)
            for _, _, _, _, r, d in budget_candidates[:2]
        ]
        options.append(
            {
                "id": f"whatif_budget_{needed_budget}",
                "relaxation_type": "BUDGET_RELAX",
                "title": f"Increase budget to ₹{needed_budget} (+₹{delta_inr})",
                "explanation": (
                    f"Lowest safe matching total is ₹{needed_budget} "
                    f"(₹{delta_inr} above your active ₹{policy.effective_budget} budget): "
                    f"{best_d.name} at {best_r.name} (~{best_eta} min)."
                ),
                "delta_label": f"+₹{delta_inr} budget",
                "new_budget": needed_budget,
                "dishes": sample_dishes,
                "action": {
                    "type": "set_budget",
                    "max_budget": needed_budget,
                    "dish_id": best_d.id,
                    "quantity": qty,
                    "label": f"Increase budget to ₹{needed_budget}",
                },
                "requires_user_authorization": True,
            }
        )
        seen_types.add("BUDGET_RELAX")

    # Priority 3: Reduce quantity to stay within existing budget
    if qty_candidates and len(options) < max_options:
        qty_candidates.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
        neg_q, fit_total, _, _, best_r, best_d = qty_candidates[0]
        fit_qty = -neg_q
        options.append(
            {
                "id": f"whatif_qty_{fit_qty}_{best_d.id}",
                "relaxation_type": "QUANTITY_RELAX",
                "title": f"Reduce quantity to {fit_qty}× (₹{fit_total})",
                "explanation": (
                    f"{qty}× exceeds your ₹{policy.effective_budget} budget, but {fit_qty}× {best_d.name} "
                    f"from {best_r.name} fits at ₹{fit_total} without raising your budget."
                ),
                "delta_label": f"{fit_qty}× instead of {qty}×",
                "new_quantity": fit_qty,
                "dishes": [_safe_dish_summary(best_d, best_r, profile, excluded_allergens=policy.excluded_allergens)],
                "action": {
                    "type": "add_dish",
                    "dish_id": best_d.id,
                    "quantity": fit_qty,
                    "label": f"Add {fit_qty}× (₹{fit_total})",
                },
                "requires_user_authorization": True,
            }
        )
        seen_types.add("QUANTITY_RELAX")

    # Priority 4: Relax spice preference within budget & ETA
    if spice_candidates and len(options) < max_options:
        spice_candidates.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
        _, best_eta, _, _, best_r, best_d = spice_candidates[0]
        options.append(
            {
                "id": f"whatif_spice_{best_d.id}",
                "relaxation_type": "SPICE_RELAX",
                "title": f"Try spice level {best_d.spice_level}/5 instead",
                "explanation": (
                    f"No exact spice match found, but {best_d.name} at {best_r.name} "
                    f"(spice {best_d.spice_level}/5, ₹{best_d.price}, ~{best_eta} min) matches your safety & budget rules."
                ),
                "delta_label": f"Spice {best_d.spice_level}/5",
                "dishes": [
                    _safe_dish_summary(d, r, profile, excluded_allergens=policy.excluded_allergens)
                    for _, _, _, _, r, d in spice_candidates[:2]
                ],
                "action": {
                    "type": "add_dish",
                    "dish_id": best_d.id,
                    "quantity": qty,
                    "label": f"Choose {best_d.name} (₹{best_d.price})",
                },
                "requires_user_authorization": True,
            }
        )
        seen_types.add("SPICE_RELAX")

    # Priority 5: Switch cuisine / alternative safe dish within existing budget & ETA
    if cuisine_candidates and len(options) < max_options:
        cuisine_candidates.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
        picked_dishes: list[dict[str, Any]] = []
        picked_cuisines: list[str] = []
        seen_rests: set[str] = set()
        for _, _, _, _, r, d in cuisine_candidates:
            if r.id in seen_rests:
                continue
            seen_rests.add(r.id)
            picked_dishes.append(_safe_dish_summary(d, r, profile, excluded_allergens=policy.excluded_allergens))
            if r.cuisine not in picked_cuisines:
                picked_cuisines.append(r.cuisine)
            if len(picked_dishes) >= 2:
                break
        if picked_dishes:
            top = picked_dishes[0]
            alt_cuisine = picked_cuisines[0]
            options.append(
                {
                    "id": f"whatif_cuisine_{top['dish_id']}",
                    "relaxation_type": "CUISINE_RELAX",
                    "title": f"Switch to {alt_cuisine} (within ₹{policy.effective_budget})",
                    "explanation": (
                        f"Your current constraints leave no exact match, but safe {alt_cuisine} options "
                        f"like {top['name']} at {top['restaurant_name']} (₹{top['price']}, ~{top['eta_minutes']} min) "
                        f"fit your diet, allergens, and budget."
                    ),
                    "delta_label": f"Try {alt_cuisine}",
                    "suggested_cuisine": alt_cuisine,
                    "dishes": picked_dishes,
                    "action": {
                        "type": "add_dish",
                        "dish_id": top["dish_id"],
                        "quantity": 1,
                        "label": f"Add {top['name']} (₹{top['price']})",
                    },
                    "requires_user_authorization": True,
                }
            )
            seen_types.add("CUISINE_RELAX")

    # Priority 6: Multi-constraint safe fallback ONLY when no single-dimension relaxation exists
    # (strictly preserves permanent diet, Jain, allergens, city, and open-restaurant rules)
    if not options and combined_candidates:
        combined_candidates.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
        best_total, best_eta, _, _, best_r, best_d = combined_candidates[0]
        needed_budget = current_cart_total + best_total if cart.items else best_total
        sample_dishes = [
            _safe_dish_summary(d, r, profile, excluded_allergens=policy.excluded_allergens)
            for _, _, _, _, r, d in combined_candidates[:2]
        ]
        if best_total > active_budget_cap:
            delta_inr = max(1, needed_budget - policy.effective_budget)
            options.append(
                {
                    "id": f"whatif_combo_budget_{needed_budget}",
                    "relaxation_type": "BUDGET_AND_CUISINE_RELAX",
                    "title": f"Try {best_r.cuisine} starting at ₹{needed_budget} (+₹{delta_inr})",
                    "explanation": (
                        f"No open restaurant in {profile.city} has a matching dish within ₹{policy.effective_budget}. "
                        f"The closest safe option obeying your diet and allergen rules is {best_d.name} "
                        f"at {best_r.name} (₹{needed_budget}, ~{best_eta} min)."
                    ),
                    "delta_label": f"+₹{delta_inr} & switch cuisine",
                    "new_budget": needed_budget,
                    "suggested_cuisine": best_r.cuisine,
                    "dishes": sample_dishes,
                    "action": {
                        "type": "set_budget",
                        "max_budget": needed_budget,
                        "dish_id": best_d.id,
                        "quantity": qty,
                        "label": f"Increase budget to ₹{needed_budget}",
                    },
                    "requires_user_authorization": True,
                }
            )
            blocking_counts["BUDGET_EXCEEDED"] = blocking_counts.get("BUDGET_EXCEEDED", 0) + 1
        elif policy.max_eta_minutes is not None and best_eta > policy.max_eta_minutes:
            delta_eta = best_eta - int(policy.max_eta_minutes)
            options.append(
                {
                    "id": f"whatif_combo_eta_{best_eta}",
                    "relaxation_type": "ETA_AND_CUISINE_RELAX",
                    "title": f"Try {best_r.cuisine} in ~{best_eta} min (+{delta_eta} min)",
                    "explanation": (
                        f"No open restaurant in {profile.city} has a matching dish within {policy.max_eta_minutes} min. "
                        f"The fastest safe option obeying your diet and allergen rules is {best_d.name} "
                        f"at {best_r.name} (₹{best_total}, ~{best_eta} min)."
                    ),
                    "delta_label": f"+{delta_eta} min & switch cuisine",
                    "new_eta_minutes": best_eta,
                    "suggested_cuisine": best_r.cuisine,
                    "dishes": sample_dishes,
                    "action": {
                        "type": "accept_eta_and_add",
                        "max_eta_minutes": best_eta,
                        "dish_id": best_d.id,
                        "quantity": qty,
                        "label": f"Accept {best_eta}-min delivery",
                    },
                    "requires_user_authorization": True,
                }
            )
            blocking_counts["ETA_EXCEEDED"] = blocking_counts.get("ETA_EXCEEDED", 0) + 1

    # Build plain-English blocking summary + collapsible technical diagnostics
    primary_blockers: list[str] = []
    if blocking_counts.get("ETA_EXCEEDED"):
        primary_blockers.append(f"delivery time cap ({policy.max_eta_minutes} min)")
    if blocking_counts.get("BUDGET_EXCEEDED"):
        primary_blockers.append(f"active budget (₹{policy.effective_budget})")
    if blocking_counts.get("SPICE_LEVEL_FILTERED"):
        primary_blockers.append("requested spice level")
    if not primary_blockers:
        primary_blockers.append("exact dish or cuisine availability in open restaurants")

    blocking_summary = (
        f"No exact match satisfied all constraints simultaneously (blocked primarily by {', '.join(primary_blockers)}). "
        "Your diet, allergen, city, and open-restaurant rules remain strictly enforced."
    )

    return {
        "ok": True,
        "city": profile.city,
        "blocking_summary": blocking_summary,
        "safe_alternatives_exist": len(options) > 0,
        "active_constraints": {
            "diet": policy.diet_label,
            "excluded_allergens": sorted(policy.excluded_allergens),
            "effective_budget": policy.effective_budget,
            "max_eta_minutes": policy.max_eta_minutes,
        },
        "immutable_safety_rules": [
            f"diet:{policy.diet_label}",
            *[f"no_{a}" for a in sorted(policy.excluded_allergens)],
            f"city:{profile.city}",
            "open_restaurants_only",
            "explicit_user_authorization",
        ],
        "blocking_counts": blocking_counts,
        "technical_details": {
            "blocking_counts": blocking_counts,
            "evaluated_restaurants": len(restaurants),
            "relaxable_dimensions": ["budget", "eta", "quantity", "spice", "cuisine"],
            "non_relaxable_dimensions": ["diet", "jain", "allergens", "city", "is_open", "authentication"],
        },
        "options": options[:max_options],
        "allergen_note": ALLERGEN_DISCLAIMER,
    }
