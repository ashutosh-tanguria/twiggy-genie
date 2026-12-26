"""Genie Optimizer & Smart Combo Builder — deterministic constraint-aware meal planning.

Core principles:
- Separates HARD constraints (authenticated diet, allergens, explicit budget, open restaurant,
  valid quantities, ETA cap, individual diner restrictions) from SOFT optimization objectives
  (rating, lower cost, faster delivery, course variety, cuisine match, spice preference, usuals).
- Uses bounded combinatorial search over real catalogue data (never delegates numerical
  constraint satisfaction to an LLM; never fabricates prices, dishes, or nutrition claims).
- Prioritizes same-restaurant combinations so cart addition & ETA remain realistic and atomic.
- For multiple diners, applies the strictest relevant restrictions (diet intersection + allergen
  union) to shared dishes and never implies real-world kitchen cross-contamination safety.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from backend.app.cache import CachedDishRecord, CachedRestaurantRecord
from backend.app.commerce import (
    _CUISINE_ALIASES,
    _SWEET_KEYWORDS,
    _get_or_create_cart,
    _load_city_catalogue,
)
from backend.app.config import get_settings
from backend.app.models import User
from backend.app.policies import (
    ALLERGEN_DISCLAIMER,
    IST,
    EffectivePolicy,
    check_dish_safety,
    check_restaurant_available,
    compute_effective_policy,
    compute_eta_minutes,
    diet_to_rules,
    normalize_allergen_token,
    rules_to_diet_label,
)
from backend.app.preferences import compute_user_preferences
from backend.app.schemas import normalize_diet
from backend.app.trust import assess_dish_trust, summarize_trust_for_dishes
from backend.app.what_if import compute_what_if_alternatives

COMBO_MODES: dict[str, dict[str, str]] = {
    "best_value": {
        "label": "Best Value",
        "tagline": "Highest rating per rupee within budget",
    },
    "fastest": {
        "label": "Fastest Delivery",
        "tagline": "Shortest simulated ETA first",
    },
    "top_rated": {
        "label": "Top Rated",
        "tagline": "Highest-rated dishes & restaurants",
    },
    "complete_meal": {
        "label": "Complete Meal",
        "tagline": "Starter/main + side or dessert variety",
    },
    "preferred_cuisine": {
        "label": "Preferred Cuisine",
        "tagline": "Matches your requested or favourite cuisine",
    },
    "spice_lover": {
        "label": "Spice Lover",
        "tagline": "Bold spice-level picks (3/5+)",
    },
    "my_usual": {
        "label": "My Usual",
        "tagline": "Built around your safe order history",
    },
}

_STARTER_KEYWORDS = (
    "tikka", "kebab", "kabab", "samosa", "pakora", "bhaji", "chaat", "soup", "manchurian",
    "spring roll", "momos", "momo", "cutlet", "vada", "wings", "65", "chilli", "fry",
    "papdi", "bhel", "sev puri", "pani puri", "starter", "bite", "nugget", "gobi",
)
_SIDE_KEYWORDS = (
    "roti", "naan", "paratha", "parotta", "kulcha", "chapati", "phulka", "raita",
    "papad", "jeera rice", "steamed rice", "plain rice", "appam", "idiyappam", "bun",
)
_BEVERAGE_KEYWORDS = (
    "lassi", "chaas", "buttermilk", "chai", "tea", "coffee", "juice", "shake",
    "mojito", "cooler", "soda", "lemonade", "filter coffee", "sharbat",
)


def infer_dish_course(dish_name: str, cuisine: str = "") -> str:
    """Heuristically classify a catalogue dish name into a coarse course bucket.

    Grounded purely in dish name & cuisine strings; never invents nutritional claims.
    """
    low = (dish_name or "").lower()
    c_low = (cuisine or "").lower()
    if any(k in low for k in _SWEET_KEYWORDS) or "dessert" in c_low:
        return "dessert"
    if any(k in low for k in _BEVERAGE_KEYWORDS):
        return "beverage"
    if any(k in low for k in _SIDE_KEYWORDS):
        return "side"
    if any(k in low for k in _STARTER_KEYWORDS):
        return "starter"
    return "main"


def get_contextual_meal_period(now_utc: datetime | None = None) -> dict[str, Any]:
    """Return IST time-of-day soft contextual recommendation metadata.

    Soft preference only — never claims restaurants are open or closed based on time period.
    """
    now_ist = (now_utc or datetime.now(UTC)).astimezone(IST)
    hour = now_ist.hour
    if 6 <= hour < 11:
        period = "breakfast"
        greeting = "Good morning"
        preferred_cuisines = ["South Indian", "Healthy", "Street Food"]
        suggested_prompt = "Plan a quick breakfast under ₹300"
    elif 11 <= hour < 16:
        period = "lunch"
        greeting = "Good afternoon"
        preferred_cuisines = ["North Indian", "Biryani", "South Indian", "Healthy"]
        suggested_prompt = "Build a complete lunch combo under ₹450"
    elif 16 <= hour < 19:
        period = "evening_snacks"
        greeting = "Good evening"
        preferred_cuisines = ["Street Food", "South Indian", "Desserts", "Chinese"]
        suggested_prompt = "Evening snack combo under ₹300"
    else:
        period = "dinner"
        greeting = "Good evening"
        preferred_cuisines = ["North Indian", "Biryani", "Chinese", "South Indian"]
        suggested_prompt = "Plan a complete dinner for two under ₹700"
    return {
        "period": period,
        "greeting": greeting,
        "ist_hour": hour,
        "preferred_cuisines": preferred_cuisines,
        "suggested_prompt": suggested_prompt,
        "note": "Soft time-of-day suggestion in IST; restaurant availability comes strictly from catalogue status.",
    }


@dataclass
class DinerSpec:
    label: str
    diet: str | None = None
    allergens: list[str] = field(default_factory=list)


_WORD_NUMBERS: dict[str, int] = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "1": 1, "2": 2, "3": 3, "4": 4, "5": 5, "6": 6,
    "ek": 1, "do": 2, "teen": 3, "char": 4, "paanch": 5,
}


def parse_meal_plan_text(text: str, user_diet: str, user_allergens: list[str]) -> dict[str, Any]:
    """Deterministically parse natural-language meal planning requests (diners, budget, mode, courses)."""
    low = (text or "").lower()

    # 1. Number of diners
    diners_count = 1
    m_people = re.search(
        r"\b(?:for|dinner\s+for|lunch\s+for|meal\s+for|breakfast\s+for)\s+(one|two|three|four|five|six|[1-6]|ek|do|teen|char|paanch)\b",
        low,
    )
    if m_people:
        diners_count = _WORD_NUMBERS.get(m_people.group(1), 1)
    elif re.search(r"\b([2-6])\s*(?:people|persons|diners|friends|log)\b", low):
        diners_count = int(re.search(r"\b([2-6])\s*(?:people|persons|diners|friends|log)\b", low).group(1))  # type: ignore[union-attr]

    # 2. Mode detection
    mode = "complete_meal"
    if re.search(r"\b(?:best\s+value|cheapest|budget[-\s]?friendly|value\s+combo|sasta)\b", low):
        mode = "best_value"
    elif re.search(r"\b(?:fastest|quickest|jaldi|fast\s+delivery|asap)\b", low):
        mode = "fastest"
    elif re.search(r"\b(?:top\s+rated|highest\s+rated|best\s+rated)\b", low):
        mode = "top_rated"
    elif re.search(r"\b(?:spice\s+lover|extra\s+spicy|very\s+spicy|teekha\s+combo)\b", low):
        mode = "spice_lover"
    elif re.search(r"\b(?:my\s+usual|usual\s+combo|mera\s+usual)\b", low):
        mode = "my_usual"

    # 3. Course preference
    include_dessert = bool(re.search(r"\b(?:dessert|sweet|meetha|complete\s+meal|full\s+meal)\b", low))
    include_starter = bool(re.search(r"\b(?:starter|appetizer|complete\s+meal|full\s+meal)\b", low))

    # 4. Individual diner diets & allergies mentioned in text
    diners: list[DinerSpec] = []
    veg_count = 0
    jain_count = 0
    m_veg = re.search(r"\b(one|two|three|four|[1-4])\s+(?:is|are)?\s*(?:strictly\s+)?veg(?:etarian)?\b", low)
    if m_veg:
        veg_count = min(diners_count, _WORD_NUMBERS.get(m_veg.group(1), 0))
    m_jain = re.search(r"\b(one|two|three|four|[1-4])\s+(?:is|are)?\s*jain\b", low)
    if m_jain:
        jain_count = min(diners_count, _WORD_NUMBERS.get(m_jain.group(1), 0))

    diner_extra_allergens: list[str] = []
    for raw_a in ("dairy", "peanut", "tree_nut", "nut", "gluten", "soy", "egg", "shellfish", "milk"):
        if re.search(rf"\b(?:one|someone|friend|diner|has\s+a?)\b[^.!?\n]{{0,24}}\b{raw_a}\s*(?:allergy|allergic|free)\b", low):
            norm = normalize_allergen_token(raw_a)
            if norm and norm not in diner_extra_allergens:
                diner_extra_allergens.append(norm)

    for i in range(diners_count):
        if i < jain_count:
            d_diet = "jain"
        elif i < jain_count + veg_count:
            d_diet = "veg"
        else:
            d_diet = user_diet
        d_allergens = list(user_allergens)
        if i == diners_count - 1 and diner_extra_allergens:
            for a in diner_extra_allergens:
                if a not in d_allergens:
                    d_allergens.append(a)
        diners.append(DinerSpec(label=f"Diner {i + 1}", diet=d_diet, allergens=sorted(set(d_allergens))))

    # 5. Budget extraction
    budget: int | None = None
    m_bud = re.search(r"\b(?:under|within|below|max|budget(?:\s+of)?)\s*(?:₹|rs\.?|inr)?\s*(\d{1,2},?\d{3}|\d{2,5})\b", low)
    if m_bud:
        val = int(m_bud.group(1).replace(",", ""))
        if 50 <= val <= 50000:
            budget = val

    # 6. Cuisine extraction
    cuisine: str | None = None
    for alias, canon in _CUISINE_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", low):
            cuisine = canon
            break

    return {
        "diners_count": diners_count,
        "diners": diners,
        "mode": mode,
        "budget": budget,
        "cuisine": cuisine,
        "include_starter": include_starter,
        "include_dessert": include_dessert,
        "shared_dishes": diners_count > 1 and bool(re.search(r"\b(?:shared|sharing|together|family|group|for\s+(?:two|three|four|[2-6]))\b", low)),
    }


def _policy_for_diner(base_policy: EffectivePolicy, diner: DinerSpec) -> EffectivePolicy:
    """Compute strictest policy for an individual diner (never weakens authenticated user's rules)."""
    allowed_veg = set(base_policy.allowed_veg_types)
    jain_req = base_policy.jain_required
    if diner.diet:
        try:
            d_veg, d_jain = diet_to_rules(normalize_diet(diner.diet))
            allowed_veg = allowed_veg & d_veg
            jain_req = jain_req or d_jain
        except ValueError:
            pass
    if not allowed_veg:
        allowed_veg = {"veg"}
    excluded = set(base_policy.excluded_allergens)
    for a in diner.allergens:
        norm = normalize_allergen_token(a)
        if norm:
            excluded.add(norm)
    return EffectivePolicy(
        city=base_policy.city,
        allowed_veg_types=allowed_veg,
        jain_required=jain_req,
        excluded_allergens=excluded,
        effective_budget=base_policy.effective_budget,
        profile_budget=base_policy.profile_budget,
        max_eta_minutes=base_policy.max_eta_minutes,
        diet_label=rules_to_diet_label(allowed_veg, jain_req),
        budget_override_active=base_policy.budget_override_active,
    )


def _strictest_shared_policy(base_policy: EffectivePolicy, diners: list[DinerSpec]) -> EffectivePolicy:
    """Strictest intersection of diets + union of allergens across authenticated user & all diners."""
    allowed_veg = set(base_policy.allowed_veg_types)
    jain_req = base_policy.jain_required
    excluded = set(base_policy.excluded_allergens)
    for d in diners:
        dp = _policy_for_diner(base_policy, d)
        allowed_veg = allowed_veg & dp.allowed_veg_types
        jain_req = jain_req or dp.jain_required
        excluded |= dp.excluded_allergens
    if not allowed_veg:
        allowed_veg = {"veg"}
    return EffectivePolicy(
        city=base_policy.city,
        allowed_veg_types=allowed_veg,
        jain_required=jain_req,
        excluded_allergens=excluded,
        effective_budget=base_policy.effective_budget,
        profile_budget=base_policy.profile_budget,
        max_eta_minutes=base_policy.max_eta_minutes,
        diet_label=rules_to_diet_label(allowed_veg, jain_req),
        budget_override_active=base_policy.budget_override_active,
    )


def _dish_objective_score(
    dish: CachedDishRecord,
    rest: CachedRestaurantRecord,
    eta: int,
    *,
    mode: str,
    preferred_cuisines: set[str],
    usual_dish_ids: set[str],
    preferred_spice: float | None,
) -> float:
    """Deterministic objective score (higher is better) for candidate ranking within hard constraints."""
    rating_score = dish.rating * 12.0 + rest.rating * 6.0
    value_score = (dish.rating / max(50.0, float(dish.price))) * 1800.0
    speed_score = max(0.0, (60.0 - float(eta)) * 1.4)
    cuisine_bonus = 18.0 if rest.cuisine.lower() in preferred_cuisines else 0.0
    usual_bonus = 35.0 if dish.id in usual_dish_ids else 0.0
    spice_bonus = 0.0
    if mode == "spice_lover":
        spice_bonus = dish.spice_level * 12.0
    elif preferred_spice is not None:
        spice_bonus = max(0.0, 8.0 - abs(dish.spice_level - preferred_spice) * 3.0)

    if mode == "best_value":
        return value_score * 1.8 + rating_score * 0.5 + speed_score * 0.3 + cuisine_bonus * 0.3
    if mode == "fastest":
        return speed_score * 2.2 + rating_score * 0.6 + value_score * 0.3
    if mode == "top_rated":
        return rating_score * 2.0 + value_score * 0.2 + speed_score * 0.2 + cuisine_bonus * 0.4
    if mode == "preferred_cuisine":
        return cuisine_bonus * 2.5 + rating_score + speed_score * 0.4 + value_score * 0.4
    if mode == "spice_lover":
        return spice_bonus * 2.2 + rating_score * 0.8 + speed_score * 0.3
    if mode == "my_usual":
        return usual_bonus * 2.5 + cuisine_bonus + rating_score * 0.8 + spice_bonus
    # complete_meal default
    return rating_score + value_score * 0.5 + speed_score * 0.4 + cuisine_bonus * 0.6 + usual_bonus * 0.4 + spice_bonus


def optimize_meal_plans_service(
    db: Session,
    user: User,
    *,
    mode: str = "complete_meal",
    budget: int | None = None,
    diners_count: int = 1,
    diners: list[dict[str, Any]] | None = None,
    cuisine: str | None = None,
    max_eta_minutes: int | None = None,
    include_starter: bool = False,
    include_dessert: bool = False,
    shared_dishes: bool = False,
    max_plans: int = 3,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Run bounded combinatorial optimization over the real city catalogue to build 1-3 safe meal plans."""
    profile = user.profile
    cart = _get_or_create_cart(db, user)
    mode_key = mode.strip().lower() if mode and mode.strip().lower() in COMBO_MODES else "complete_meal"

    # Hard base policy from authenticated user (budget may tighten, never silently raise above policy!)
    base_policy = compute_effective_policy(
        profile,
        cart,
        filter_max_budget=budget if (budget is not None and budget > 0) else None,
        filter_max_eta=max_eta_minutes,
    )
    target_budget = base_policy.effective_budget
    if budget is not None and budget > 0:
        # Respect explicit user budget cap; if user asked for higher than default, note budget cap honestly
        target_budget = min(base_policy.effective_budget, budget) if budget <= base_policy.effective_budget else base_policy.effective_budget

    # Build diner specifications
    diner_specs: list[DinerSpec] = []
    if diners:
        for idx, d in enumerate(diners[:8]):
            diner_specs.append(
                DinerSpec(
                    label=str(d.get("label") or f"Diner {idx + 1}"),
                    diet=d.get("diet"),
                    allergens=[str(a) for a in (d.get("allergens") or [])],
                )
            )
    else:
        n = max(1, min(int(diners_count or 1), 8))
        for idx in range(n):
            diner_specs.append(DinerSpec(label=f"Diner {idx + 1}", diet=base_policy.diet_label, allergens=[]))

    n_diners = len(diner_specs)
    diner_policies = [_policy_for_diner(base_policy, d) for d in diner_specs]
    shared_policy = _strictest_shared_policy(base_policy, diner_specs)

    # Soft preferences from PostgreSQL memory, Food Passport & IST time context
    prefs = compute_user_preferences(db, user, now_utc=now_utc) if getattr(profile, "personalization_enabled", True) else None
    meal_ctx = get_contextual_meal_period(now_utc)
    preferred_cuisines: set[str] = set()
    cuisine_filter: str | None = None
    if cuisine and cuisine.strip():
        c_low = cuisine.strip().lower()
        cuisine_filter = _CUISINE_ALIASES.get(c_low, c_low)
        preferred_cuisines.add(cuisine_filter)
    else:
        passport_cuisines = list(getattr(profile, "preferred_cuisines", None) or [])
        if passport_cuisines:
            preferred_cuisines.update(c.strip().lower() for c in passport_cuisines if c and c.strip())
        elif prefs and prefs.get("favourite_cuisines"):
            preferred_cuisines.update(c["cuisine"].lower() for c in prefs["favourite_cuisines"][:2])
        else:
            preferred_cuisines.update(c.lower() for c in meal_ctx["preferred_cuisines"])

    usual_dish_ids: set[str] = set()
    preferred_spice: float | None = (
        float(profile.preferred_spice_level)
        if getattr(profile, "preferred_spice_level", None) is not None
        else None
    )
    if prefs and prefs.get("has_history"):
        usual_dish_ids = {d["dish_id"] for d in (prefs.get("reorder_suggestions") or [])}
        if preferred_spice is None:
            preferred_spice = prefs.get("preferred_spice_level")

    restaurants = _load_city_catalogue(db, profile.city)
    candidate_plans: list[tuple[float, int, int, str, dict[str, Any]]] = []

    for rest in restaurants:
        if check_restaurant_available(rest, profile.city, now_utc) is not None:
            continue
        if cuisine_filter and cuisine_filter not in rest.cuisine.lower():
            continue

        # Pre-filter dishes eligible for each diner & for shared dishes (respecting hard ETA + safety)
        shared_eligible: list[tuple[float, int, CachedDishRecord, str]] = []
        per_diner_eligible: list[list[tuple[float, int, CachedDishRecord, str]]] = [[] for _ in range(n_diners)]

        for dish in rest.dishes:
            if check_dish_safety(dish, base_policy) is not None:
                continue
            _, _, eta = compute_eta_minutes(profile, rest, dish.prep_minutes)
            if base_policy.max_eta_minutes is not None and eta > base_policy.max_eta_minutes:
                continue
            course = infer_dish_course(dish.name, rest.cuisine)
            sc = _dish_objective_score(
                dish,
                rest,
                eta,
                mode=mode_key,
                preferred_cuisines=preferred_cuisines,
                usual_dish_ids=usual_dish_ids,
                preferred_spice=preferred_spice,
            )
            if check_dish_safety(dish, shared_policy) is None:
                shared_eligible.append((sc, eta, dish, course))
            for idx, dp in enumerate(diner_policies):
                if check_dish_safety(dish, dp) is None:
                    per_diner_eligible[idx].append((sc, eta, dish, course))

        if any(not pool for pool in per_diner_eligible):
            continue

        # Sort each diner's pool by objective score desc, then price asc
        for pool in per_diner_eligible:
            pool.sort(key=lambda x: (-x[0], x[2].price, x[2].id))
        shared_eligible.sort(key=lambda x: (-x[0], x[2].price, x[2].id))

        # Bounded greedy + budget-feasible backtracking search for this restaurant
        selected_slots: list[dict[str, Any]] = []
        total_cost = 0
        feasible = True

        # Step A: Assign one main (or best affordable) dish per diner, ensuring remaining budget covers remaining diners
        min_prices = [min(item[2].price for item in pool) for pool in per_diner_eligible]
        if sum(min_prices) > target_budget:
            continue

        used_dish_ids: set[str] = set()
        for idx, pool in enumerate(per_diner_eligible):
            reserve_for_rest = sum(min_prices[idx + 1 :])
            max_for_this = target_budget - total_cost - reserve_for_rest
            if max_for_this <= 0:
                feasible = False
                break

            # Prefer mains first, and prefer variety across diners when budget allows
            mains_pref = [p for p in pool if p[2].price <= max_for_this and p[3] == "main"]
            any_pref = [p for p in pool if p[2].price <= max_for_this]
            candidates = mains_pref or any_pref
            if not candidates:
                feasible = False
                break

            # Pick top distinct dish if available for variety, else top candidate
            chosen = next((c for c in candidates if c[2].id not in used_dish_ids), candidates[0])
            sc, eta, dish, course = chosen
            used_dish_ids.add(dish.id)
            total_cost += dish.price
            is_item_shared = shared_dishes and (check_dish_safety(dish, shared_policy) is None)
            selected_slots.append(
                {
                    "dish": dish,
                    "course": course,
                    "score": sc,
                    "eta": eta,
                    "assigned_to": "Shared" if is_item_shared else diner_specs[idx].label,
                    "is_shared": is_item_shared,
                }
            )

        if not feasible or not selected_slots:
            continue

        # Step B: Add complementary course(s) (starter / side / dessert) from SHARED-SAFE pool if budget allows
        want_courses: list[str] = []
        present_courses = {s["course"] for s in selected_slots}
        if mode_key == "complete_meal" or include_starter or include_dessert:
            if (include_starter or mode_key == "complete_meal") and "starter" not in present_courses:
                want_courses.append("starter")
            if (include_dessert or mode_key == "complete_meal") and "dessert" not in present_courses:
                want_courses.append("dessert")
            if "side" not in present_courses and len(want_courses) < 2:
                want_courses.append("side")

        for target_course in want_courses:
            rem = target_budget - total_cost
            if rem < 40:
                break
            extra_pool = [
                p for p in shared_eligible
                if p[3] == target_course and p[2].price <= rem and p[2].id not in used_dish_ids
            ]
            if extra_pool:
                sc, eta, dish, course = extra_pool[0]
                used_dish_ids.add(dish.id)
                total_cost += dish.price
                selected_slots.append(
                    {
                        "dish": dish,
                        "course": course,
                        "score": sc,
                        "eta": eta,
                        "assigned_to": "Shared" if n_diners > 1 else diner_specs[0].label,
                        "is_shared": n_diners > 1,
                    }
                )

        # Aggregate identical dishes into clean cart lines
        merged: dict[str, dict[str, Any]] = {}
        max_prep = 0
        courses_set: set[str] = set()
        for slot in selected_slots:
            d: CachedDishRecord = slot["dish"]
            max_prep = max(max_prep, d.prep_minutes)
            courses_set.add(slot["course"])
            if d.id in merged:
                merged[d.id]["quantity"] += 1
                merged[d.id]["line_total"] = merged[d.id]["unit_price"] * merged[d.id]["quantity"]
                if slot["assigned_to"] not in merged[d.id]["assigned_to"]:
                    merged[d.id]["assigned_to"] += f", {slot['assigned_to']}"
            else:
                merged[d.id] = {
                    "dish_id": d.id,
                    "name": d.name,
                    "quantity": 1,
                    "unit_price": d.price,
                    "line_total": d.price,
                    "course": slot["course"],
                    "assigned_to": slot["assigned_to"],
                    "is_shared": slot["is_shared"],
                    "veg_type": d.veg_type,
                    "jain_friendly": d.jain_friendly,
                    "spice_level": d.spice_level,
                    "allergens": list(d.allergens),
                    "rating": d.rating,
                    "prep_minutes": d.prep_minutes,
                    "trust": assess_dish_trust(d, excluded_allergens=shared_policy.excluded_allergens),
                }

        items_list = list(merged.values())
        slot_dishes = [slot["dish"] for slot in selected_slots]
        plan_trust = summarize_trust_for_dishes(slot_dishes, excluded_allergens=shared_policy.excluded_allergens)
        if not plan_trust["safe_to_order"]:
            continue
        dist_km, _, plan_eta = compute_eta_minutes(profile, rest, max_prep)
        if base_policy.max_eta_minutes is not None and plan_eta > base_policy.max_eta_minutes:
            continue

        avg_rating = round(sum(it["rating"] for it in items_list) / len(items_list), 2)
        course_variety_bonus = len(courses_set) * (14.0 if mode_key == "complete_meal" else 5.0)
        plan_score = (
            sum(s["score"] for s in selected_slots) / len(selected_slots)
            + course_variety_bonus
            + (8.0 if len(items_list) > 1 else 0.0)
        )

        # Build honest, human-understandable reason
        reason_bits: list[str] = []
        if mode_key == "best_value":
            reason_bits.append(f"Great value at ₹{total_cost} (saves ₹{target_budget - total_cost})")
        elif mode_key == "fastest":
            reason_bits.append(f"Fastest simulated ETA (~{plan_eta} min)")
        elif mode_key == "top_rated":
            reason_bits.append(f"Top-rated picks (avg {avg_rating}★, restaurant {rest.rating:.1f}★)")
        elif mode_key == "spice_lover":
            max_sp = max(it["spice_level"] for it in items_list)
            reason_bits.append(f"High-spice selection (up to {max_sp}/5 spice)")
        elif mode_key == "my_usual":
            usual_hits = [it["name"] for it in items_list if it["dish_id"] in usual_dish_ids]
            reason_bits.append(
                f"Includes your usual ({usual_hits[0]})" if usual_hits else f"Matches your favourite {rest.cuisine} taste"
            )
        else:
            course_str = " + ".join(sorted(courses_set))
            reason_bits.append(f"Balanced {course_str} combo from one kitchen")
        if n_diners > 1:
            reason_bits.append(f"covers all {n_diners} diners within ₹{target_budget}")

        plan_sig = hashlib.sha256(
            f"{rest.id}:{mode_key}:{','.join(f'{i['dish_id']}x{i['quantity']}' for i in items_list)}".encode()
        ).hexdigest()[:10]

        constraints_satisfied = [
            f"City: {profile.city} (open restaurant)",
            f"Diet: {shared_policy.diet_label if n_diners > 1 else base_policy.diet_label}",
            f"Budget: ₹{total_cost} / ₹{target_budget}",
            f"Simulated ETA: ~{plan_eta} min",
        ]
        if shared_policy.excluded_allergens:
            constraints_satisfied.append(
                f"Excludes declared: {', '.join(sorted(shared_policy.excluded_allergens))}"
            )

        plan_obj = {
            "plan_id": f"plan_{plan_sig}",
            "mode": mode_key,
            "mode_label": COMBO_MODES[mode_key]["label"],
            "restaurant": {
                "restaurant_id": rest.id,
                "name": rest.name,
                "cuisine": rest.cuisine,
                "rating": rest.rating,
                "city": rest.city,
                "distance_km": dist_km,
                "eta_minutes": plan_eta,
            },
            "diners_count": n_diners,
            "items": items_list,
            "item_count": sum(it["quantity"] for it in items_list),
            "total_amount": total_cost,
            "budget_limit": target_budget,
            "budget_remaining": target_budget - total_cost,
            "eta_minutes": plan_eta,
            "distance_km": dist_km,
            "avg_rating": avg_rating,
            "courses": sorted(courses_set),
            "reason": "; ".join(reason_bits) + ".",
            "constraints_satisfied": constraints_satisfied,
            "requires_high_value_ack": total_cost > get_settings().high_value_threshold_inr,
            "trust": plan_trust,
            "allergen_note": ALLERGEN_DISCLAIMER,
        }
        candidate_plans.append((-plan_score, plan_eta, total_cost, rest.id, plan_obj))

    all_plan_objs = [p for _, _, _, _, p in candidate_plans]
    pareto_frontier = _extract_pareto_frontier(all_plan_objs)
    chosen_plans = _select_distinct_negotiator_plans(
        pareto_frontier,
        all_plan_objs,
        max_plans=max_plans,
        requested_mode=mode_key,
    )
    _attach_verified_tradeoffs(chosen_plans)

    what_if_data: dict[str, Any] | None = None
    if not chosen_plans:
        what_if_data = compute_what_if_alternatives(
            db,
            user,
            cuisine=cuisine_filter,
            max_total=target_budget,
            max_eta_minutes=max_eta_minutes,
            quantity=n_diners,
            now_utc=now_utc,
        )

    return {
        "ok": True,
        "mode": mode_key,
        "mode_label": COMBO_MODES[mode_key]["label"],
        "optimization_method": "pareto_frontier_multi_objective",
        "city": profile.city,
        "diners_count": n_diners,
        "budget_limit": target_budget,
        "meal_context": meal_ctx,
        "evaluated_candidates": len(all_plan_objs),
        "pareto_frontier_size": len(pareto_frontier),
        "plans": chosen_plans,
        "plan_count": len(chosen_plans),
        "what_if": what_if_data,
        "allergen_note": ALLERGEN_DISCLAIMER,
        "course_note": "Meal course labels (starter/main/side/dessert) are inferred from catalogue dish names; no nutritional claims are made.",
    }


def _dominates(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """Return True if plan `a` Pareto-dominates plan `b` across (lower cost, lower ETA, higher avg_rating, higher variety)."""
    a_cost, b_cost = int(a["total_amount"]), int(b["total_amount"])
    a_eta, b_eta = int(a["eta_minutes"]), int(b["eta_minutes"])
    a_rat, b_rat = float(a["avg_rating"]), float(b["avg_rating"])
    a_var, b_var = len(a.get("courses") or []), len(b.get("courses") or [])

    no_worse = (a_cost <= b_cost) and (a_eta <= b_eta) and (a_rat >= b_rat) and (a_var >= b_var)
    strictly_better = (a_cost < b_cost) or (a_eta < b_eta) or (a_rat > b_rat) or (a_var > b_var)
    return no_worse and strictly_better


def _extract_pareto_frontier(plans: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deterministically extract all non-dominated plans from feasible candidates."""
    frontier: list[dict[str, Any]] = []
    for cand in plans:
        if not any(_dominates(other, cand) for other in plans if other is not cand):
            cand["pareto_optimal"] = True
            frontier.append(cand)
        else:
            cand["pareto_optimal"] = False
    return frontier


def _select_distinct_negotiator_plans(
    frontier: list[dict[str, Any]],
    all_plans: list[dict[str, Any]],
    *,
    max_plans: int = 3,
    requested_mode: str = "complete_meal",
) -> list[dict[str, Any]]:
    """Select up to 3 genuinely distinct non-dominated recommendations:
    Best Value, Fastest Delivery, and Best Rated / Balanced Choice.
    """
    pool = frontier if frontier else all_plans
    if not pool:
        return []

    chosen: list[dict[str, Any]] = []
    used_rest_ids: set[str] = set()

    def _pick(
        label: str,
        role_key: str,
        key_fn,
        source_pool: list[dict[str, Any]],
    ) -> None:
        if len(chosen) >= max_plans:
            return
        available = [p for p in source_pool if p["restaurant"]["restaurant_id"] not in used_rest_ids]
        if not available:
            return
        available.sort(key=key_fn)
        winner = dict(available[0])
        winner["pareto_role"] = role_key
        winner["pareto_label"] = label
        used_rest_ids.add(winner["restaurant"]["restaurant_id"])
        chosen.append(winner)

    # Order the 3 distinct Pareto corners so the requested mode leads cleanly
    roles = [
        (
            "Best Value",
            "best_value",
            lambda p: (int(p["total_amount"]), -float(p["avg_rating"]), int(p["eta_minutes"]), p["plan_id"]),
        ),
        (
            "Fastest Delivery",
            "fastest",
            lambda p: (int(p["eta_minutes"]), int(p["total_amount"]), -float(p["avg_rating"]), p["plan_id"]),
        ),
        (
            "Best Rated" if requested_mode == "top_rated" else "Balanced Choice",
            "best_rated",
            lambda p: (-float(p["avg_rating"]), -len(p.get("courses") or []), int(p["total_amount"]), int(p["eta_minutes"]), p["plan_id"]),
        ),
    ]
    if requested_mode == "fastest":
        roles = [roles[1], roles[0], roles[2]]
    elif requested_mode in ("top_rated", "complete_meal", "preferred_cuisine", "spice_lover", "my_usual"):
        roles = [roles[2], roles[0], roles[1]]

    for label, role_key, key_fn in roles:
        _pick(label, role_key, key_fn, pool)

    # If frontier had fewer than max_plans distinct restaurants, fill remaining slots from all feasible candidates
    if len(chosen) < max_plans and len(all_plans) > len(chosen):
        for label, role_key, key_fn in roles:
            if len(chosen) >= max_plans:
                break
            _pick(label, role_key, key_fn, all_plans)

    return chosen


def _attach_verified_tradeoffs(plans: list[dict[str, Any]]) -> None:
    """Compute strictly catalogue-verified price, ETA, and rating trade-offs across selected plans."""
    if not plans:
        return
    if len(plans) == 1:
        plans[0]["tradeoff_summary"] = "Only feasible non-dominated option under your active constraints."
        plans[0]["tradeoffs"] = []
        return

    cheapest = min(plans, key=lambda p: (int(p["total_amount"]), int(p["eta_minutes"])))
    fastest = min(plans, key=lambda p: (int(p["eta_minutes"]), int(p["total_amount"])))
    top_rated = max(plans, key=lambda p: (float(p["avg_rating"]), -int(p["total_amount"])))

    for p in plans:
        notes: list[str] = []
        cost = int(p["total_amount"])
        eta = int(p["eta_minutes"])
        rating = float(p["avg_rating"])

        if p is cheapest and fastest is not p:
            saved = int(fastest["total_amount"]) - cost
            extra_eta = eta - int(fastest["eta_minutes"])
            if saved > 0 and extra_eta > 0:
                notes.append(
                    f"Save ₹{saved} by accepting an additional {extra_eta} minutes of estimated delivery time vs {fastest['restaurant']['name']}."
                )
            elif saved > 0:
                notes.append(f"Lowest verified total at ₹{cost} (saves ₹{saved} vs {fastest['restaurant']['name']}).")

        if p is fastest and cheapest is not p:
            faster_by = int(cheapest["eta_minutes"]) - eta
            extra_cost = cost - int(cheapest["total_amount"])
            if faster_by > 0 and extra_cost > 0:
                notes.append(
                    f"Arrives ~{faster_by} minutes faster than {cheapest['restaurant']['name']} for ₹{extra_cost} more."
                )
            elif faster_by > 0:
                notes.append(f"Fastest simulated ETA (~{eta} min, {faster_by} min quicker than {cheapest['restaurant']['name']}).")

        if p is top_rated and cheapest is not p:
            rating_gain = round(rating - float(cheapest["avg_rating"]), 2)
            extra_cost = cost - int(cheapest["total_amount"])
            if rating_gain > 0 and extra_cost > 0:
                notes.append(
                    f"+{rating_gain:.2f}★ higher dish rating than {cheapest['restaurant']['name']} for ₹{extra_cost} more."
                )
            elif rating_gain > 0:
                notes.append(f"Highest average dish rating ({rating:.2f}★) among selected options.")

        if not notes:
            notes.append(
                f"₹{cost} verified total · ~{eta} min simulated ETA · {rating:.2f}★ avg rating."
            )

        p["tradeoffs"] = notes
        p["tradeoff_summary"] = notes[0]
