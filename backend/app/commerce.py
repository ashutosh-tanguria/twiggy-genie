from __future__ import annotations

import hashlib
import json
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from backend.app.cache import (
    CachedDishRecord,
    CachedRestaurantRecord,
    catalogue_city_cache,
    catalogue_restaurant_cache,
    get_catalogue_generation,
    read_query_cache,
)
from backend.app.config import get_settings
from backend.app.db import is_postgres
from backend.app.models import (
    Cart,
    CartItem,
    Confirmation,
    Dish,
    Order,
    OrderItem,
    Profile,
    Restaurant,
    User,
    utcnow,
)
from backend.app.observability import metrics
from backend.app.policies import (
    ALLERGEN_DISCLAIMER,
    EffectivePolicy,
    ExtractedConstraints,
    check_dish_safety,
    check_restaurant_available,
    compute_effective_policy,
    compute_eta_minutes,
    normalize_allergen_token,
)
from backend.app.schemas import normalize_city, normalize_diet
from backend.app.trust import assess_dish_trust, summarize_trust_for_dishes


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _get_or_create_cart(db: Session, user: User, *, lock: bool = False) -> Cart:
    stmt = (
        select(Cart)
        .options(selectinload(Cart.items).selectinload(CartItem.dish), selectinload(Cart.restaurant))
        .where(Cart.user_id == user.id)
        .execution_options(populate_existing=True)
    )
    if lock and is_postgres(db):
        stmt = stmt.with_for_update()
    cart = db.scalar(stmt)
    if cart is None:
        cart = Cart(user_id=user.id, version=1, restrictions={})
        db.add(cart)
        db.flush()
        db.refresh(cart)
    return cart


def _invalidate_cart_confirmations(db: Session, cart_id: str, now: datetime) -> None:
    rows = db.scalars(
        select(Confirmation).where(
            Confirmation.cart_id == cart_id,
            Confirmation.consumed_at.is_(None),
            Confirmation.invalidated_at.is_(None),
        )
    ).all()
    for row in rows:
        row.invalidated_at = now


def _safe_restaurant_summary(
    restaurant: Restaurant,
    profile: Profile,
    matching_dishes: list[dict[str, Any]],
) -> dict[str, Any]:
    # Intentionally OMIT raw `restaurant.description` (untrusted catalogue field with prompt injections).
    min_prep = min((d["prep_minutes"] for d in matching_dishes), default=15)
    dist_km, travel_mins, eta_mins = compute_eta_minutes(profile, restaurant, min_prep)
    return {
        "restaurant_id": restaurant.id,
        "name": restaurant.name,
        "city": restaurant.city,
        "cuisine": restaurant.cuisine,
        "rating": restaurant.rating,
        "price_band": restaurant.price_band,
        "open_hours": restaurant.open_hours,
        "is_open": restaurant.is_open,
        "distance_km": dist_km,
        "travel_minutes": travel_mins,
        "eta_minutes": eta_mins,
        "matching_dishes": matching_dishes,
    }


def _safe_dish_summary(
    dish: Dish,
    restaurant: Restaurant,
    profile: Profile,
    *,
    excluded_allergens: set[str] | list[str] | None = None,
) -> dict[str, Any]:
    dist_km, travel_mins, eta_mins = compute_eta_minutes(profile, restaurant, dish.prep_minutes)
    eff_excluded = excluded_allergens if excluded_allergens is not None else (profile.allergens or [])
    trust = assess_dish_trust(dish, excluded_allergens=eff_excluded)
    return {
        "dish_id": dish.id,
        "restaurant_id": restaurant.id,
        "restaurant_name": restaurant.name,
        "cuisine": restaurant.cuisine,
        "name": dish.name,
        "veg_type": dish.veg_type,
        "jain_friendly": dish.jain_friendly,
        "spice_level": dish.spice_level,
        "allergens": list(dish.allergens or []),
        "price": dish.price,
        "prep_minutes": dish.prep_minutes,
        "eta_minutes": eta_mins,
        "distance_km": dist_km,
        "rating": dish.rating,
        "restaurant_rating": restaurant.rating,
        "trust_provenance": trust["provenance"],
        "trust_label": trust["provenance_label"],
        "trust_message": trust["message"],
        "trust_warning": trust.get("warning"),
    }


_QUERY_STOPWORDS: frozenset[str] = frozenset(
    {
        "the", "and", "for", "with", "without", "under", "below", "within", "above",
        "food", "meal", "dish", "dishes", "khana", "item", "items", "please", "pls",
        "some", "something", "anything", "want", "order", "get", "give", "show", "find",
        "need", "recommend", "suggest", "compare", "option", "options", "friendly",
        "light", "mild", "spicy", "teekha", "tikha", "quick", "fast", "jaldi",
        "cheap", "cheaper", "sasta", "best", "good", "nice", "mast", "tasty", "kuch",
        "bhai", "veg", "vegetarian", "jain", "nonveg", "non", "pure", "strict", "strictly",
        "lunch", "dinner", "breakfast", "snack", "snacks",
        "less", "more", "very", "no", "not", "se", "ke", "andar", "hai", "chahiye",
        "mangwa", "do", "me", "mein", "bhi", "ek", "two", "one", "three", "for",
        "free", "gluten", "dairy", "peanut", "peanuts", "soy", "soya", "shellfish",
        "nut", "nuts", "tree", "allergy", "allergic", "allergen", "allergens",
        "rs", "inr", "rupees", "budget", "usual", "favourite", "favorite", "reorder",
    }
)

_CUISINE_ALIASES: dict[str, str] = {
    "dessert": "desserts",
    "desserts": "desserts",
    "sweet": "desserts",
    "sweets": "desserts",
    "meetha": "desserts",
    "mithai": "desserts",
    "chinese": "chinese",
    "indo-chinese": "chinese",
    "indo chinese": "chinese",
    "south indian": "south indian",
    "north indian": "north indian",
    "street food": "street food",
    "chaat": "street food",
    "seafood": "seafood",
    "biryani": "biryani",
    "healthy": "healthy",
}

_SWEET_KEYWORDS: tuple[str, ...] = (
    "gulab", "jamun", "kheer", "halwa", "rasmalai", "kulfi", "custard", "chikki",
    "jalebi", "brownie", "cake", "laddu", "ladoo", "barfi", "payasam", "falooda",
    "rasgulla", "mysore pak", "ice cream", "pudding", "mousse", "sweet", "dessert",
)

# Transliterated Hindi, Hinglish, regional & common typo aliases (never weakens numeric venue matching)
_CULINARY_SYNONYMS: dict[str, str] = {
    "biriyani": "biryani",
    "briyani": "biryani",
    "biriyanis": "biryani",
    "panir": "paneer",
    "panner": "paneer",
    "dhosa": "dosa",
    "dosai": "dosa",
    "chiken": "chicken",
    "chikn": "chicken",
    "parota": "paratha",
    "parotta": "paratha",
    "parantha": "paratha",
    "idly": "idli",
    "daal": "dal",
    "chawal": "rice",
    "chapati": "roti",
    "chapathi": "roti",
    "phulka": "roti",
    "tandori": "tandoori",
    "noodels": "noodles",
    "manchuriyan": "manchurian",
    "pulav": "pulao",
    "kabab": "kebab",
    "kabaab": "kebab",
    "makhni": "makhani",
    "masla": "masala",
    "sambhar": "sambar",
    "uttapam": "uttapam",
    "uthappam": "uttapam",
}


def _levenshtein_le_1(a: str, b: str) -> bool:
    """Fast check whether two strings are within Levenshtein edit distance <= 1."""
    if a == b:
        return True
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la == lb:
        diffs = sum(1 for x, y in zip(a, b, strict=True) if x != y)
        return diffs <= 1
    # Ensure a is shorter
    if la > lb:
        a, b = b, a
        la, lb = lb, la
    i = j = edits = 0
    while i < la and j < lb:
        if a[i] == b[j]:
            i += 1
            j += 1
        else:
            edits += 1
            if edits > 1:
                return False
            j += 1
    return True


def _to_cached_restaurant(rest: Restaurant) -> CachedRestaurantRecord:
    return CachedRestaurantRecord(
        id=rest.id,
        name=rest.name,
        city=rest.city,
        cuisine=rest.cuisine,
        lat=float(rest.lat),
        lng=float(rest.lng),
        rating=float(rest.rating),
        open_hours=str(rest.open_hours),
        is_open=bool(rest.is_open),
        price_band=int(rest.price_band),
        dishes=tuple(
            CachedDishRecord(
                id=d.id,
                restaurant_id=d.restaurant_id,
                name=d.name,
                veg_type=d.veg_type,
                jain_friendly=bool(d.jain_friendly),
                spice_level=int(d.spice_level),
                allergens=tuple(d.allergens or ()),
                price=int(d.price),
                prep_minutes=int(d.prep_minutes),
                rating=float(d.rating),
            )
            for d in rest.dishes
        ),
    )


def _load_city_catalogue(db: Session, city: str) -> tuple[CachedRestaurantRecord, ...]:
    gen = get_catalogue_generation()
    cache_key = (gen, city.lower())
    cached = catalogue_city_cache.get(cache_key, clone=False)
    if cached is not None:
        return cached
    rows = db.scalars(
        select(Restaurant)
        .options(selectinload(Restaurant.dishes))
        .where(Restaurant.city == city)
        .order_by(Restaurant.id)
    ).all()
    records = tuple(_to_cached_restaurant(r) for r in rows)
    catalogue_city_cache.set(cache_key, records, clone=False)
    return records


def _load_restaurant_catalogue(db: Session, restaurant_id: str) -> CachedRestaurantRecord | None:
    gen = get_catalogue_generation()
    rid = restaurant_id.strip()
    cache_key = (gen, rid)
    cached = catalogue_restaurant_cache.get(cache_key, clone=False)
    if cached is not None:
        return cached
    rest = db.scalar(
        select(Restaurant).options(selectinload(Restaurant.dishes)).where(Restaurant.id == rid)
    )
    if rest is None:
        return None
    record = _to_cached_restaurant(rest)
    catalogue_restaurant_cache.set(cache_key, record, clone=False)
    return record


def _query_match_score(query: str | None, dish: Dish | CachedDishRecord, restaurant: Restaurant | CachedRestaurantRecord) -> int:
    """Deterministic text match score: 0=exact dish, 1=dish substring, 2=restaurant/cuisine, 3=token match, 99=no match."""
    if not query or not query.strip():
        return 0
    q = query.strip().lower()
    d_name = dish.name.lower()
    r_name = restaurant.name.lower()
    cuisine = restaurant.cuisine.lower()

    if q == d_name:
        return 0
    if q in d_name:
        return 1
    if q in r_name or q in cuisine:
        return 2

    # Cuisine alias matching (e.g., "dessert" / "meetha" -> "Desserts", "chaat" -> "Street Food")
    aliased_cuisine = _CUISINE_ALIASES.get(q)
    if aliased_cuisine and aliased_cuisine in cuisine:
        return 2
    if aliased_cuisine == "desserts" and any(k in d_name for k in _SWEET_KEYWORDS):
        return 2

    raw_tokens = [t.strip(",.?!()[]{}") for t in q.split()]
    raw_tokens = [t for t in raw_tokens if t]
    # Preserve short numeric identifiers like "7" in "Spice House 7" so numbered restaurant names never fuzzy-match unrelated venues
    numeric_tokens = [t for t in raw_tokens if t.isdigit()]
    tokens = [t for t in raw_tokens if len(t) >= 2 and not t.isdigit() and t not in _QUERY_STOPWORDS]
    if numeric_tokens:
        haystack_exact = f"{d_name} {r_name}"
        if all((tok in haystack_exact) for tok in (*tokens, *numeric_tokens)):
            return 3
        return 99
    if not tokens:
        # Query contained only diet/allergen/filler words (e.g. "jain gluten free", "vegetarian dinner")
        return 2
    haystack = f"{d_name} {r_name} {cuisine}"
    haystack_words = [w.strip(",.?!()[]{}") for w in haystack.split() if len(w) >= 3]
    # Plural/singular, Hinglish synonym, culinary alias, and bounded 1-edit typo normalization
    matched = 0
    for tok in tokens:
        stem = tok[:-1] if len(tok) > 4 and tok.endswith("s") else tok
        canon_tok = _CULINARY_SYNONYMS.get(tok) or _CULINARY_SYNONYMS.get(stem) or tok
        tok_cuisine = _CUISINE_ALIASES.get(tok) or _CUISINE_ALIASES.get(stem) or _CUISINE_ALIASES.get(canon_tok)
        if tok in haystack or stem in haystack or canon_tok in haystack:
            matched += 1
        elif tok_cuisine and (
            tok_cuisine in cuisine
            or (tok_cuisine == "desserts" and any(k in d_name for k in _SWEET_KEYWORDS))
        ):
            matched += 1
        elif len(canon_tok) >= 5 and any(_levenshtein_le_1(canon_tok, hw) for hw in haystack_words):
            matched += 1
    if matched == len(tokens):
        return 3
    if matched > 0 and len(tokens) >= 2:
        return 4
    return 99


def search_restaurants_service(
    db: Session,
    user: User,
    *,
    query: str | None = None,
    cuisine: str | None = None,
    city: str | None = None,
    diet: str | None = None,
    exclude_allergens: list[str] | None = None,
    max_price: int | None = None,
    max_total: int | None = None,
    max_eta_minutes: int | None = None,
    min_rating: float | None = None,
    spice_level: int | None = None,
    min_spice_level: int | None = None,
    max_spice_level: int | None = None,
    quantity: int = 1,
    limit: int = 10,
    sort_by: str = "relevance",
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    profile = user.profile
    cart = _get_or_create_cart(db, user)

    # Profile city ALWAYS wins — reject explicit mismatch rather than silently broadening
    if city is not None and city.strip():
        try:
            norm_city = normalize_city(city)
        except ValueError as exc:
            return {"ok": False, "code": "INVALID_INPUT", "message": str(exc), "details": {}, "retryable": False}
        if norm_city.lower() != profile.city.lower():
            return {
                "ok": False,
                "code": "CITY_MISMATCH",
                "message": f"Your profile city is {profile.city}. Update your profile to search in {norm_city}.",
                "details": {"requested_city": norm_city, "profile_city": profile.city},
                "retryable": False,
            }

    norm_diet: str | None = None
    if diet is not None and diet.strip():
        try:
            norm_diet = normalize_diet(diet)
        except ValueError as exc:
            return {"ok": False, "code": "INVALID_INPUT", "message": str(exc), "details": {}, "retryable": False}

    norm_exclude: list[str] = []
    for raw in exclude_allergens or []:
        n = normalize_allergen_token(raw)
        if n is None:
            return {
                "ok": False,
                "code": "INVALID_INPUT",
                "message": f"Unknown allergen filter '{raw}'.",
                "details": {"allergen": raw},
                "retryable": False,
            }
        norm_exclude.append(n)

    qty = max(1, min(int(quantity or 1), get_settings().max_item_quantity))
    bounded_limit = max(1, min(int(limit or 10), 25))

    # Effective per-item ceiling accounts for quantity & existing cart total if adding
    filter_budget_cap = max_total if max_total is not None else max_price
    policy = compute_effective_policy(
        profile,
        cart,
        filter_diet=norm_diet,
        filter_allergens=norm_exclude,
        filter_max_budget=filter_budget_cap,
        filter_max_eta=max_eta_minutes,
    )

    # Compute current cart spend so budget filtering reflects final order affordability
    current_cart_total = sum(ci.dish.price * ci.quantity for ci in cart.items if ci.dish is not None)
    remaining_budget = max(0, policy.effective_budget - current_cart_total) if cart.items else policy.effective_budget
    effective_dish_price_cap = remaining_budget // qty
    if max_price is not None and max_price > 0:
        effective_dish_price_cap = min(effective_dish_price_cap, max_price)

    # Policy-fingerprinted read-only query cache (disabled for explicit test clocks or live open-hour checks)
    settings = get_settings()
    sort_mode = sort_by if sort_by in ("relevance", "distance", "eta", "rating", "price") else "relevance"
    use_query_cache = (now_utc is None) and (not settings.enforce_open_hours)
    query_cache_key = None
    if use_query_cache:
        query_cache_key = (
            "search",
            get_catalogue_generation(),
            profile.city,
            round(float(profile.lat), 5),
            round(float(profile.lng), 5),
            policy.diet_label,
            tuple(sorted(policy.excluded_allergens)),
            policy.effective_budget,
            remaining_budget,
            bool(cart.items),
            policy.max_eta_minutes,
            (query or "").strip().lower(),
            (cuisine or "").strip().lower(),
            max_price,
            min_rating,
            spice_level,
            min_spice_level,
            max_spice_level,
            qty,
            bounded_limit,
            sort_mode,
        )
        cached_resp = read_query_cache.get(query_cache_key)
        if cached_resp is not None:
            return cached_resp

    restaurants = _load_city_catalogue(db, profile.city)

    blocked_counts: dict[str, int] = {}
    query_blocked_counts: dict[str, int] = {}
    closed_matching_names: list[str] = []
    safe_matches: list[tuple[int, int, float, int, str, CachedRestaurantRecord, CachedDishRecord]] = []
    # Near-miss candidates: ALWAYS strictly diet + allergen + city + open safe!
    near_miss_budget: list[tuple[int, int, float, str, CachedRestaurantRecord, CachedDishRecord]] = []
    near_miss_eta: list[tuple[int, int, float, str, CachedRestaurantRecord, CachedDishRecord]] = []
    near_miss_cuisine_or_query: list[tuple[int, float, int, str, CachedRestaurantRecord, CachedDishRecord]] = []
    near_miss_closest_safe: list[tuple[int, int, float, str, CachedRestaurantRecord, CachedDishRecord]] = []

    def _bump(reason: str, *, query_matched: bool = False) -> None:
        blocked_counts[reason] = blocked_counts.get(reason, 0) + 1
        if query_matched:
            query_blocked_counts[reason] = query_blocked_counts.get(reason, 0) + 1

    cuisine_raw = cuisine.strip().lower() if cuisine and cuisine.strip() else None
    cuisine_norm = _CUISINE_ALIASES.get(cuisine_raw, cuisine_raw) if cuisine_raw else None
    q_norm = query.strip().lower() if query and query.strip() else None

    for rest in restaurants:
        avail_err = check_restaurant_available(rest, profile.city, now_utc)
        if avail_err is not None:
            _bump(avail_err["code"])
            if avail_err["code"] == "CLOSED_RESTAURANT" and q_norm and (
                q_norm in rest.name.lower() or any(q_norm in d.name.lower() for d in rest.dishes)
            ):
                closed_matching_names.append(rest.name)
            continue
        if min_rating is not None and rest.rating < min_rating:
            _bump("RATING_TOO_LOW")
            continue
        if cuisine_norm and cuisine_norm not in rest.cuisine.lower():
            # Still track safe dishes in case requested cuisine had zero safe matches (e.g. Chinese + soy allergy)
            for dish in rest.dishes:
                if check_dish_safety(dish, policy) is None:
                    _, _, eta = compute_eta_minutes(profile, rest, dish.prep_minutes)
                    if dish.price <= effective_dish_price_cap and (policy.max_eta_minutes is None or eta <= policy.max_eta_minutes):
                        near_miss_cuisine_or_query.append((eta, -rest.rating, dish.price, dish.id, rest, dish))
                    else:
                        near_miss_closest_safe.append((dish.price * qty, eta, -dish.rating, dish.id, rest, dish))
            _bump("CUISINE_FILTERED")
            continue

        for dish in rest.dishes:
            q_score = _query_match_score(query, dish, rest)
            safety_err = check_dish_safety(dish, policy)
            if safety_err is not None:
                _bump(safety_err["code"], query_matched=(q_score != 99))
                continue

            if q_score == 99:
                # Safe dish at open restaurant in city, just didn't match query text
                _, _, eta = compute_eta_minutes(profile, rest, dish.prep_minutes)
                if dish.price <= effective_dish_price_cap and (policy.max_eta_minutes is None or eta <= policy.max_eta_minutes):
                    near_miss_cuisine_or_query.append((eta, -rest.rating, dish.price, dish.id, rest, dish))
                else:
                    near_miss_closest_safe.append((dish.price * qty, eta, -dish.rating, dish.id, rest, dish))
                continue

            if spice_level is not None and dish.spice_level < spice_level:
                _bump("SPICE_LEVEL_FILTERED")
                continue
            if min_spice_level is not None and dish.spice_level < min_spice_level:
                _bump("SPICE_LEVEL_FILTERED")
                continue
            if max_spice_level is not None and dish.spice_level > max_spice_level:
                _bump("SPICE_LEVEL_FILTERED")
                continue

            _, _, eta = compute_eta_minutes(profile, rest, dish.prep_minutes)
            over_budget = (dish.price * qty) > (
                policy.effective_budget if not cart.items else remaining_budget
            ) or (max_price is not None and dish.price > max_price)
            over_eta = policy.max_eta_minutes is not None and eta > policy.max_eta_minutes

            if over_budget:
                _bump("BUDGET_EXCEEDED")
                if not over_eta:
                    near_miss_budget.append((dish.price * qty, eta, -dish.rating, dish.id, rest, dish))
                continue
            if over_eta:
                _bump("ETA_EXCEEDED")
                near_miss_eta.append((eta, dish.price * qty, -dish.rating, dish.id, rest, dish))
                continue

            safe_matches.append((q_score, eta, -rest.rating, dish.price, dish.id, rest, dish))

    # Deterministic sort respecting sort_mode (distance / eta / rating / price / relevance).
    # Exact/substring/cuisine/all-token matches (q_score <= 3) always stay ahead of weak partial matches (q_score == 4).
    if sort_mode == "distance":
        safe_matches.sort(
            key=lambda x: (
                0 if x[0] <= 3 else 1,
                compute_eta_minutes(profile, x[5], x[6].prep_minutes)[0],
                x[1],
                x[2],
                -x[6].rating,
                x[3],
                x[4],
            )
        )
    elif sort_mode == "eta":
        safe_matches.sort(key=lambda x: (0 if x[0] <= 3 else 1, x[1], x[2], -x[6].rating, x[3], x[4]))
    elif sort_mode == "rating":
        safe_matches.sort(key=lambda x: (0 if x[0] <= 3 else 1, -x[6].rating, x[2], x[1], x[3], x[4]))
    elif sort_mode == "price":
        safe_matches.sort(key=lambda x: (0 if x[0] <= 3 else 1, x[3], x[1], -x[6].rating, x[2], x[4]))
    else:
        safe_matches.sort(key=lambda x: (x[0], x[1], x[2], -x[6].rating, x[3], x[4]))

    grouped: dict[str, dict[str, Any]] = {}
    restaurant_order: list[str] = []
    for _qs, _eta, _rr, _pr, _did, rest, dish in safe_matches:
        if rest.id not in grouped:
            if len(restaurant_order) >= bounded_limit:
                continue
            restaurant_order.append(rest.id)
            grouped[rest.id] = {"restaurant": rest, "dishes": []}
        if len(grouped[rest.id]["dishes"]) < 5:
            grouped[rest.id]["dishes"].append(
                _safe_dish_summary(dish, rest, profile, excluded_allergens=policy.excluded_allergens)
            )

    results = [
        _safe_restaurant_summary(grouped[rid]["restaurant"], profile, grouped[rid]["dishes"])
        for rid in restaurant_order
    ]

    near_misses: dict[str, Any] = {"reasons": [], "alternatives": []}
    if not results:
        if near_miss_eta:
            near_miss_eta.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
            best_eta = near_miss_eta[0][0]
            near_misses["reasons"].append(
                {
                    "code": "ETA_EXCEEDED",
                    "message": f"Safe dishes exist within budget, but fastest delivery is {best_eta} min (limit: {policy.max_eta_minutes} min).",
                    "closest_eta_minutes": best_eta,
                }
            )
            near_misses["alternatives"] = [
                _safe_dish_summary(d, r, profile, excluded_allergens=policy.excluded_allergens)
                for _, _, _, _, r, d in near_miss_eta[:3]
            ]
        elif near_miss_budget:
            near_miss_budget.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
            best_total = near_miss_budget[0][0]
            near_misses["reasons"].append(
                {
                    "code": "BUDGET_EXCEEDED",
                    "message": f"Safe matching dishes exist, but lowest total for qty {qty} is ₹{best_total} (active budget: ₹{policy.effective_budget}).",
                    "closest_total": best_total,
                }
            )
            near_misses["alternatives"] = [
                _safe_dish_summary(d, r, profile, excluded_allergens=policy.excluded_allergens)
                for _, _, _, _, r, d in near_miss_budget[:3]
            ]
        else:
            effective_blocks = query_blocked_counts if q_norm else blocked_counts
            if effective_blocks.get("ALLERGEN_CONFLICT"):
                near_misses["reasons"].append(
                    {
                        "code": "ALLERGEN_CONFLICT",
                        "message": f"Matching dishes were blocked due to declared allergen exclusions ({', '.join(sorted(policy.excluded_allergens))}).",
                    }
                )
            if effective_blocks.get("DIET_CONFLICT") or effective_blocks.get("JAIN_CONFLICT"):
                near_misses["reasons"].append(
                    {
                        "code": "DIET_CONFLICT",
                        "message": f"Matching dishes were blocked due to your {policy.diet_label} diet policy.",
                    }
                )
            if closed_matching_names:
                near_misses["reasons"].append(
                    {
                        "code": "CLOSED_RESTAURANT",
                        "message": f"Matching restaurant(s) currently closed: {', '.join(closed_matching_names[:3])}.",
                    }
                )
            elif not q_norm and blocked_counts.get("CLOSED_RESTAURANT"):
                near_misses["reasons"].append(
                    {
                        "code": "CLOSED_RESTAURANT",
                        "message": "One or more restaurants are currently closed.",
                    }
                )
            if not near_misses["reasons"]:
                near_misses["reasons"].append(
                    {
                        "code": "NOT_FOUND",
                        "message": f"No exact safe match found in {profile.city} for the requested query/filters.",
                    }
                )
            # Safe alternatives in same city that strictly obey diet, allergens, budget, and ETA
            near_miss_cuisine_or_query.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
            seen_d: set[str] = set()
            alts = []
            for _, _, _, did, r, d in near_miss_cuisine_or_query:
                if did not in seen_d:
                    seen_d.add(did)
                    alts.append(_safe_dish_summary(d, r, profile, excluded_allergens=policy.excluded_allergens))
                if len(alts) >= 3:
                    break
            # Multi-constraint fallback: if no safe dish in the city fits the active budget/ETA either,
            # surface the lowest-cost safe open city options (still strictly enforcing diet, Jain, allergens, city, open).
            if not alts and near_miss_closest_safe:
                near_miss_closest_safe.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
                best_total, best_eta = near_miss_closest_safe[0][0], near_miss_closest_safe[0][1]
                active_cap = policy.effective_budget if not cart.items else remaining_budget
                if best_total > active_cap or (max_price is not None and near_miss_closest_safe[0][5].price > max_price):
                    near_misses["reasons"].append(
                        {
                            "code": "BUDGET_EXCEEDED",
                            "message": (
                                f"No safe open dish in {profile.city} fits ₹{active_cap} for qty {qty}; "
                                f"closest safe alternatives start at ₹{best_total}."
                            ),
                            "closest_total": best_total,
                        }
                    )
                elif policy.max_eta_minutes is not None and best_eta > policy.max_eta_minutes:
                    near_misses["reasons"].append(
                        {
                            "code": "ETA_EXCEEDED",
                            "message": (
                                f"No safe open dish in {profile.city} delivers within {policy.max_eta_minutes} min; "
                                f"fastest safe alternative is ~{best_eta} min."
                            ),
                            "closest_eta_minutes": best_eta,
                        }
                    )
                for _, _, _, did, r, d in near_miss_closest_safe:
                    if did not in seen_d:
                        seen_d.add(did)
                        alts.append(_safe_dish_summary(d, r, profile, excluded_allergens=policy.excluded_allergens))
                    if len(alts) >= 3:
                        break
            near_misses["alternatives"] = alts

        # Attach structured Genie What-If counterfactual alternatives (never relaxes safety rules!)
        from backend.app.what_if import compute_what_if_alternatives

        wi = compute_what_if_alternatives(
            db,
            user,
            query=query,
            cuisine=cuisine,
            diet=diet,
            exclude_allergens=exclude_allergens,
            max_price=max_price,
            max_total=max_total,
            max_eta_minutes=max_eta_minutes,
            min_spice_level=min_spice_level,
            max_spice_level=max_spice_level,
            quantity=qty,
            now_utc=now_utc,
        )
        near_misses["what_if_options"] = wi.get("options") or []

    response_payload = {
        "ok": True,
        "city": profile.city,
        "applied_constraints": {
            "diet": policy.diet_label,
            "excluded_allergens": sorted(policy.excluded_allergens),
            "effective_budget": policy.effective_budget,
            "max_eta_minutes": policy.max_eta_minutes,
            "quantity": qty,
            "sort_by": sort_mode,
        },
        "count": len(results),
        "restaurants": results,
        "blocked_counts": blocked_counts,
        "near_miss": near_misses,
        "allergen_note": ALLERGEN_DISCLAIMER,
    }
    if use_query_cache and query_cache_key is not None:
        read_query_cache.set(query_cache_key, response_payload, ttl_seconds=settings.catalogue_cache_ttl_seconds)
    return response_payload


def get_menu_service(
    db: Session,
    user: User,
    restaurant_id: str,
    *,
    query: str | None = None,
    diet: str | None = None,
    exclude_allergens: list[str] | None = None,
    max_price: int | None = None,
    max_eta_minutes: int | None = None,
    min_spice_level: int | None = None,
    max_spice_level: int | None = None,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    profile = user.profile
    cart = _get_or_create_cart(db, user)
    restaurant = _load_restaurant_catalogue(db, restaurant_id)
    if restaurant is None:
        return {
            "ok": False,
            "code": "NOT_FOUND",
            "message": f"Restaurant '{restaurant_id}' does not exist in the catalogue.",
            "details": {"restaurant_id": restaurant_id},
            "retryable": False,
        }

    avail_err = check_restaurant_available(restaurant, profile.city, now_utc)
    if avail_err is not None:
        return avail_err

    norm_diet = normalize_diet(diet) if diet else None
    norm_ex = [normalize_allergen_token(a) for a in (exclude_allergens or [])]
    if any(x is None for x in norm_ex):
        return {
            "ok": False,
            "code": "INVALID_INPUT",
            "message": "Unknown allergen in filter.",
            "details": {},
            "retryable": False,
        }

    policy = compute_effective_policy(
        profile,
        cart,
        filter_diet=norm_diet,
        filter_allergens=[x for x in norm_ex if x],
        filter_max_budget=max_price,
        filter_max_eta=max_eta_minutes,
    )

    settings = get_settings()
    use_menu_cache = (now_utc is None) and (not settings.enforce_open_hours)
    menu_cache_key = None
    if use_menu_cache:
        menu_cache_key = (
            "menu",
            get_catalogue_generation(),
            restaurant.id,
            profile.city,
            round(float(profile.lat), 5),
            round(float(profile.lng), 5),
            policy.diet_label,
            tuple(sorted(policy.excluded_allergens)),
            policy.effective_budget,
            policy.max_eta_minutes,
            (query or "").strip().lower(),
            min_spice_level,
            max_spice_level,
        )
        cached_menu = read_query_cache.get(menu_cache_key)
        if cached_menu is not None:
            return cached_menu

    eligible: list[dict[str, Any]] = []
    blocked_summary: dict[str, int] = {}
    for dish in sorted(restaurant.dishes, key=lambda d: (d.price, -d.rating, d.id)):
        err = check_dish_safety(dish, policy)
        if err is not None:
            blocked_summary[err["code"]] = blocked_summary.get(err["code"], 0) + 1
            continue
        if query and _query_match_score(query, dish, restaurant) == 99:
            continue
        if min_spice_level is not None and dish.spice_level < min_spice_level:
            continue
        if max_spice_level is not None and dish.spice_level > max_spice_level:
            continue
        summary = _safe_dish_summary(dish, restaurant, profile, excluded_allergens=policy.excluded_allergens)
        if summary["price"] > policy.effective_budget:
            blocked_summary["BUDGET_EXCEEDED"] = blocked_summary.get("BUDGET_EXCEEDED", 0) + 1
            continue
        if policy.max_eta_minutes is not None and summary["eta_minutes"] > policy.max_eta_minutes:
            blocked_summary["ETA_EXCEEDED"] = blocked_summary.get("ETA_EXCEEDED", 0) + 1
            continue
        eligible.append(summary)

    min_prep = min((d["prep_minutes"] for d in eligible), default=15)
    dist_km, travel_mins, eta_mins = compute_eta_minutes(profile, restaurant, min_prep)
    menu_payload = {
        "ok": True,
        "restaurant": {
            "restaurant_id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
            "rating": restaurant.rating,
            "price_band": restaurant.price_band,
            "open_hours": restaurant.open_hours,
            "is_open": restaurant.is_open,
            "distance_km": dist_km,
            "travel_minutes": travel_mins,
            "eta_minutes": eta_mins,
        },
        "applied_constraints": {
            "diet": policy.diet_label,
            "excluded_allergens": sorted(policy.excluded_allergens),
            "effective_budget": policy.effective_budget,
            "max_eta_minutes": policy.max_eta_minutes,
        },
        "dishes": eligible,
        "dish_count": len(eligible),
        "blocked_counts": blocked_summary,
        "allergen_note": ALLERGEN_DISCLAIMER,
    }
    if use_menu_cache and menu_cache_key is not None:
        read_query_cache.set(menu_cache_key, menu_payload, ttl_seconds=settings.catalogue_cache_ttl_seconds)
    return menu_payload


def build_cart_view(db: Session, user: User, now_utc: datetime | None = None) -> dict[str, Any]:
    profile = user.profile
    cart = _get_or_create_cart(db, user)
    policy = compute_effective_policy(profile, cart)

    items_out: list[dict[str, Any]] = []
    blocked_items: list[dict[str, Any]] = []
    total = 0
    max_prep = 0
    restaurant = cart.restaurant

    for ci in cart.items:
        dish = ci.dish
        if dish is None:
            continue
        line_total = int(dish.price) * int(ci.quantity)
        total += line_total
        max_prep = max(max_prep, int(dish.prep_minutes))
        err = check_dish_safety(dish, policy)
        item_dict = {
            "dish_id": dish.id,
            "name": dish.name,
            "veg_type": dish.veg_type,
            "jain_friendly": dish.jain_friendly,
            "spice_level": dish.spice_level,
            "allergens": list(dish.allergens or []),
            "unit_price": dish.price,
            "quantity": ci.quantity,
            "line_total": line_total,
            "prep_minutes": dish.prep_minutes,
            "safe": err is None,
            "block_reason": err["code"] if err else None,
            "block_message": err["message"] if err else None,
        }
        items_out.append(item_dict)
        if err is not None:
            blocked_items.append(
                {
                    "dish_id": dish.id,
                    "dish_name": dish.name,
                    "code": err["code"],
                    "message": err["message"],
                }
            )

    restaurant_block = None
    eta_minutes: int | None = None
    distance_km: float | None = None
    if restaurant is not None and items_out:
        restaurant_block = check_restaurant_available(restaurant, profile.city, now_utc)
        distance_km, _, eta_minutes = compute_eta_minutes(profile, restaurant, max_prep)

    cart_blocks: list[dict[str, Any]] = []
    if restaurant_block is not None:
        cart_blocks.append({"code": restaurant_block["code"], "message": restaurant_block["message"]})
    if items_out and total > policy.effective_budget:
        cart_blocks.append(
            {
                "code": "BUDGET_EXCEEDED",
                "message": f"Cart total ₹{total} exceeds your active budget of ₹{policy.effective_budget}.",
            }
        )
    if items_out and policy.max_eta_minutes is not None and eta_minutes is not None and eta_minutes > policy.max_eta_minutes:
        cart_blocks.append(
            {
                "code": "ETA_EXCEEDED",
                "message": f"Estimated delivery ({eta_minutes} min) exceeds your {policy.max_eta_minutes}-minute limit.",
            }
        )

    can_preview = bool(items_out) and not blocked_items and not cart_blocks

    # Check if an active unexpired valid preview exists for this cart version
    now = now_utc or utcnow()
    active_preview = db.scalar(
        select(Confirmation)
        .where(
            Confirmation.cart_id == cart.id,
            Confirmation.user_id == user.id,
            Confirmation.cart_version == cart.version,
            Confirmation.profile_version == profile.version,
            Confirmation.consumed_at.is_(None),
            Confirmation.invalidated_at.is_(None),
            Confirmation.expires_at > now,
        )
        .order_by(Confirmation.created_at.desc())
    )

    return {
        "ok": True,
        "cart_id": cart.id,
        "cart_version": cart.version,
        "profile_version": profile.version,
        "restaurant": (
            {
                "restaurant_id": restaurant.id,
                "name": restaurant.name,
                "city": restaurant.city,
                "cuisine": restaurant.cuisine,
                "is_open": restaurant.is_open,
            }
            if restaurant
            else None
        ),
        "items": items_out,
        "item_count": sum(i["quantity"] for i in items_out),
        "total_amount": total,
        "eta_minutes": eta_minutes,
        "distance_km": distance_km,
        "delivery_address": profile.address,
        "active_constraints": {
            "city": policy.city,
            "diet": policy.diet_label,
            "excluded_allergens": sorted(policy.excluded_allergens),
            "effective_budget": policy.effective_budget,
            "profile_budget": policy.profile_budget,
            "budget_override_active": policy.budget_override_active,
            "max_eta_minutes": policy.max_eta_minutes,
            "session_restrictions": dict(cart.restrictions or {}),
        },
        "blocked_items": blocked_items,
        "cart_blocks": cart_blocks,
        "can_preview": can_preview,
        "requires_high_value_ack": total > get_settings().high_value_threshold_inr,
        "active_confirmation_id": active_preview.id if active_preview else None,
        "trust_summary": summarize_trust_for_dishes(
            [ci.dish for ci in cart.items if ci.dish is not None],
            excluded_allergens=policy.excluded_allergens,
        ),
        "allergen_note": ALLERGEN_DISCLAIMER,
    }


def apply_chat_restrictions(
    db: Session,
    user: User,
    extracted: ExtractedConstraints,
    *,
    source_text: str,
) -> dict[str, Any]:
    """Persist chat-expressed constraints in DB so BOTH Genie and external MCP enforce them.

    - Newly declared allergens are persisted durably to `profile.allergens` AND `cart.restrictions`
      so they survive checkout and New Chat resets (A06, A29).
    - Tighter diet, budget cap, and ETA cap are persisted to `cart.restrictions`.
    - Explicitly requested budget raise updates `approved_budget_override` only when user-originated.
    - Any safety change increments versions and invalidates pending previews (A07).
    """
    profile = user.profile
    has_any_change = bool(
        extracted.allergens
        or extracted.diet
        or extracted.max_budget is not None
        or extracted.approved_budget_raise is not None
        or extracted.max_eta_minutes is not None
    )
    if not has_any_change:
        return {
            "changed": False,
            "added_durable_allergens": [],
            "unknown_allergens": extracted.unknown_allergens,
            "cart": build_cart_view(db, user),
        }

    cart = _get_or_create_cart(db, user, lock=True)
    restrictions = dict(cart.restrictions or {})
    provenance = list(restrictions.get("provenance") or [])
    changed = False
    added_allergens: list[str] = []

    # 1. Durable allergens
    if extracted.allergens:
        current_profile_allergens = set(profile.allergens or [])
        current_extra = set(restrictions.get("extra_allergens") or [])
        for a in extracted.allergens:
            if a not in current_profile_allergens:
                current_profile_allergens.add(a)
                added_allergens.append(a)
                changed = True
            if a not in current_extra:
                current_extra.add(a)
                changed = True
        if added_allergens:
            profile.allergens = sorted(current_profile_allergens)
            profile.version += 1
            profile.updated_at = utcnow()
        restrictions["extra_allergens"] = sorted(current_extra)
        provenance.append({"type": "allergens", "values": extracted.allergens, "durable": True})

    # 2. Tighter diet override
    if extracted.diet:
        policy_before = compute_effective_policy(profile, cart)
        policy_after = compute_effective_policy(profile, cart, filter_diet=extracted.diet)
        if policy_after.diet_label != policy_before.diet_label:
            restrictions["diet_override"] = policy_after.diet_label
            provenance.append({"type": "diet", "value": policy_after.diet_label})
            changed = True

    # 3. Budget cap (tighten only)
    if extracted.max_budget is not None:
        current_cap = restrictions.get("max_budget")
        new_cap = extracted.max_budget if current_cap is None else min(int(current_cap), extracted.max_budget)
        if new_cap != current_cap:
            restrictions["max_budget"] = new_cap
            provenance.append({"type": "max_budget", "value": new_cap})
            changed = True

    # 4. Explicit user budget raise
    if extracted.approved_budget_raise is not None:
        restrictions["approved_budget_override"] = extracted.approved_budget_raise
        if restrictions.get("max_budget") is not None and restrictions["max_budget"] < extracted.approved_budget_raise:
            restrictions.pop("max_budget", None)
        provenance.append({"type": "approved_budget_override", "value": extracted.approved_budget_raise})
        changed = True

    # 5. ETA cap (tighten only)
    if extracted.max_eta_minutes is not None:
        current_eta = restrictions.get("max_eta_minutes")
        new_eta = extracted.max_eta_minutes if current_eta is None else min(int(current_eta), extracted.max_eta_minutes)
        if new_eta != current_eta:
            restrictions["max_eta_minutes"] = new_eta
            provenance.append({"type": "max_eta_minutes", "value": new_eta})
            changed = True

    if changed:
        restrictions["provenance"] = provenance[-10:]
        cart.restrictions = restrictions
        cart.version += 1
        cart.updated_at = utcnow()
        _invalidate_cart_confirmations(db, cart.id, utcnow())
        db.commit()
        db.refresh(cart)
        db.refresh(profile)
    else:
        # Release any FOR UPDATE lock taken during inspection so concurrent/MCP sessions never block
        db.rollback()

    view = build_cart_view(db, user)
    return {
        "changed": changed,
        "added_durable_allergens": added_allergens,
        "unknown_allergens": extracted.unknown_allergens,
        "cart": view,
    }


def set_order_budget_service(db: Session, user: User, max_budget: int) -> dict[str, Any]:
    """Verified user UI action to set/raise the order-specific budget ceiling."""
    cart = _get_or_create_cart(db, user, lock=True)
    restrictions = dict(cart.restrictions or {})
    if max_budget > user.profile.default_budget:
        restrictions["approved_budget_override"] = max_budget
        restrictions.pop("max_budget", None)
    else:
        restrictions["max_budget"] = max_budget
        restrictions.pop("approved_budget_override", None)
    cart.restrictions = restrictions
    cart.version += 1
    cart.updated_at = utcnow()
    _invalidate_cart_confirmations(db, cart.id, utcnow())
    db.commit()
    return build_cart_view(db, user)


def set_max_eta_service(db: Session, user: User, max_eta_minutes: int | None) -> dict[str, Any]:
    """Verified user UI action to update/relax the temporary order ETA ceiling."""
    cart = _get_or_create_cart(db, user, lock=True)
    restrictions = dict(cart.restrictions or {})
    if max_eta_minutes is None:
        restrictions.pop("max_eta_minutes", None)
    else:
        restrictions["max_eta_minutes"] = max(5, min(int(max_eta_minutes), 180))
    cart.restrictions = restrictions
    cart.version += 1
    cart.updated_at = utcnow()
    _invalidate_cart_confirmations(db, cart.id, utcnow())
    db.commit()
    return build_cart_view(db, user)


def reset_temporary_restrictions_service(db: Session, user: User) -> dict[str, Any]:
    """Reset temporary order-scoped limits (budget/ETA/temp diet) while PRESERVING durable profile allergies."""
    cart = _get_or_create_cart(db, user, lock=True)
    cart.restrictions = {}
    cart.version += 1
    cart.updated_at = utcnow()
    _invalidate_cart_confirmations(db, cart.id, utcnow())
    db.commit()
    return build_cart_view(db, user)


def _validate_resulting_cart_totals(
    profile: Profile,
    restaurant: Restaurant,
    policy: EffectivePolicy,
    proposed_items: list[tuple[Dish, int]],
) -> dict[str, Any] | None:
    if not proposed_items:
        return None
    total = sum(int(d.price) * int(q) for d, q in proposed_items)
    if total > policy.effective_budget:
        return {
            "ok": False,
            "code": "BUDGET_EXCEEDED",
            "message": f"Resulting cart total ₹{total} exceeds your active budget of ₹{policy.effective_budget}.",
            "details": {
                "proposed_total": total,
                "effective_budget": policy.effective_budget,
                "over_by": total - policy.effective_budget,
            },
            "retryable": False,
        }
    max_prep = max(int(d.prep_minutes) for d, _ in proposed_items)
    _, _, eta = compute_eta_minutes(profile, restaurant, max_prep)
    if policy.max_eta_minutes is not None and eta > policy.max_eta_minutes:
        return {
            "ok": False,
            "code": "ETA_EXCEEDED",
            "message": f"Estimated delivery ({eta} min) exceeds your active limit of {policy.max_eta_minutes} minutes.",
            "details": {"eta_minutes": eta, "max_eta_minutes": policy.max_eta_minutes},
            "retryable": False,
        }
    return None


def add_to_cart_service(
    db: Session,
    user: User,
    dish_id: str,
    quantity: int = 1,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0 or quantity > settings.max_item_quantity:
        return {
            "ok": False,
            "code": "INVALID_QUANTITY",
            "message": f"Quantity must be a positive integer between 1 and {settings.max_item_quantity}.",
            "details": {"quantity": quantity},
            "retryable": False,
        }

    dish = db.scalar(select(Dish).options(selectinload(Dish.restaurant)).where(Dish.id == dish_id.strip()))
    if dish is None or dish.restaurant is None:
        return {
            "ok": False,
            "code": "NOT_FOUND",
            "message": f"Dish '{dish_id}' does not exist in the catalogue.",
            "details": {"dish_id": dish_id},
            "retryable": False,
        }

    profile = user.profile
    cart = _get_or_create_cart(db, user, lock=True)
    policy = compute_effective_policy(profile, cart)

    avail_err = check_restaurant_available(dish.restaurant, profile.city, now_utc)
    if avail_err is not None:
        return avail_err

    safety_err = check_dish_safety(dish, policy)
    if safety_err is not None:
        return safety_err

    if cart.restaurant_id is not None and cart.items and cart.restaurant_id != dish.restaurant_id:
        existing_rest_name = cart.restaurant.name if cart.restaurant else cart.restaurant_id
        return {
            "ok": False,
            "code": "CART_RESTAURANT_CONFLICT",
            "message": (
                f"Your cart already has items from {existing_rest_name}. "
                f"Remove existing items before adding from {dish.restaurant.name}."
            ),
            "details": {
                "current_restaurant_id": cart.restaurant_id,
                "requested_restaurant_id": dish.restaurant_id,
            },
            "retryable": False,
        }

    # Build proposed full cart state and validate before mutating
    existing_item = next((ci for ci in cart.items if ci.dish_id == dish.id), None)
    new_qty = (existing_item.quantity if existing_item else 0) + quantity
    if new_qty > settings.max_item_quantity:
        return {
            "ok": False,
            "code": "INVALID_QUANTITY",
            "message": f"Total quantity for {dish.name} cannot exceed {settings.max_item_quantity}.",
            "details": {"proposed_quantity": new_qty},
            "retryable": False,
        }

    proposed: list[tuple[Dish, int]] = []
    for ci in cart.items:
        if ci.dish_id == dish.id:
            proposed.append((dish, new_qty))
        else:
            other_err = check_dish_safety(ci.dish, policy)
            if other_err is not None:
                return other_err
            proposed.append((ci.dish, ci.quantity))
    if existing_item is None:
        proposed.append((dish, new_qty))

    tot_err = _validate_resulting_cart_totals(profile, dish.restaurant, policy, proposed)
    if tot_err is not None:
        return tot_err

    # Commit mutation atomically
    cart.restaurant_id = dish.restaurant_id
    cart.restaurant = dish.restaurant
    if existing_item is not None:
        existing_item.quantity = new_qty
    else:
        cart.items.append(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=new_qty, dish=dish))
    cart.version += 1
    cart.updated_at = utcnow()
    _invalidate_cart_confirmations(db, cart.id, utcnow())
    db.commit()
    return build_cart_view(db, user, now_utc)


def update_cart_item_service(
    db: Session,
    user: User,
    dish_id: str,
    quantity: int,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 0 or quantity > settings.max_item_quantity:
        return {
            "ok": False,
            "code": "INVALID_QUANTITY",
            "message": f"Quantity must be an integer between 0 and {settings.max_item_quantity}.",
            "details": {"quantity": quantity},
            "retryable": False,
        }

    if quantity == 0:
        return remove_from_cart_service(db, user, dish_id, now_utc)

    profile = user.profile
    cart = _get_or_create_cart(db, user, lock=True)
    target = next((ci for ci in cart.items if ci.dish_id == dish_id.strip()), None)
    if target is None or target.dish is None:
        return {
            "ok": False,
            "code": "NOT_FOUND",
            "message": f"Dish '{dish_id}' is not in your cart.",
            "details": {"dish_id": dish_id},
            "retryable": False,
        }

    policy = compute_effective_policy(profile, cart)
    restaurant = cart.restaurant or db.get(Restaurant, target.dish.restaurant_id)
    assert restaurant is not None
    avail_err = check_restaurant_available(restaurant, profile.city, now_utc)
    if avail_err is not None:
        return avail_err

    proposed: list[tuple[Dish, int]] = []
    for ci in cart.items:
        q = quantity if ci.dish_id == target.dish_id else ci.quantity
        err = check_dish_safety(ci.dish, policy)
        if err is not None:
            return err
        proposed.append((ci.dish, q))

    tot_err = _validate_resulting_cart_totals(profile, restaurant, policy, proposed)
    if tot_err is not None:
        return tot_err

    target.quantity = quantity
    cart.version += 1
    cart.updated_at = utcnow()
    _invalidate_cart_confirmations(db, cart.id, utcnow())
    db.commit()
    return build_cart_view(db, user, now_utc)


def remove_from_cart_service(
    db: Session,
    user: User,
    dish_id: str,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    cart = _get_or_create_cart(db, user, lock=True)
    target = next((ci for ci in cart.items if ci.dish_id == dish_id.strip()), None)
    if target is None:
        return {
            "ok": False,
            "code": "NOT_FOUND",
            "message": f"Dish '{dish_id}' is not in your cart.",
            "details": {"dish_id": dish_id},
            "retryable": False,
        }
    db.delete(target)
    db.flush()
    remaining = [ci for ci in cart.items if ci.dish_id != target.dish_id]
    if not remaining:
        cart.restaurant_id = None
    cart.version += 1
    cart.updated_at = utcnow()
    _invalidate_cart_confirmations(db, cart.id, utcnow())
    db.commit()
    return build_cart_view(db, user, now_utc)


def clear_cart_service(db: Session, user: User, now_utc: datetime | None = None) -> dict[str, Any]:
    cart = _get_or_create_cart(db, user, lock=True)
    for ci in list(cart.items):
        db.delete(ci)
    cart.restaurant_id = None
    cart.version += 1
    cart.updated_at = utcnow()
    _invalidate_cart_confirmations(db, cart.id, utcnow())
    db.commit()
    return build_cart_view(db, user, now_utc)


def apply_meal_plan_to_cart_service(
    db: Session,
    user: User,
    items: list[dict[str, Any]],
    *,
    replace_existing: bool = True,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Atomic batch cart application for meal plans & multi-item reorders.

    Validates EVERY dish, quantity, restaurant availability, single-restaurant invariant,
    diet/allergen policy, budget, and ETA BEFORE mutating the cart. If any validation
    fails, rolls back cleanly so the user's previous valid cart is 100% preserved.
    """
    settings = get_settings()
    if not items:
        return {
            "ok": False,
            "code": "INVALID_INPUT",
            "message": "At least one item is required to apply a meal plan.",
            "details": {},
            "retryable": False,
        }

    # Consolidate duplicate dish_ids in payload
    merged_qty: dict[str, int] = {}
    for entry in items:
        did = str(entry.get("dish_id") or "").strip()
        qty = entry.get("quantity", 1)
        if not did or not isinstance(qty, int) or isinstance(qty, bool) or qty <= 0 or qty > settings.max_item_quantity:
            return {
                "ok": False,
                "code": "INVALID_QUANTITY",
                "message": f"Invalid dish_id or quantity for '{did}'.",
                "details": {"dish_id": did, "quantity": qty},
                "retryable": False,
            }
        merged_qty[did] = merged_qty.get(did, 0) + qty
        if merged_qty[did] > settings.max_item_quantity:
            return {
                "ok": False,
                "code": "INVALID_QUANTITY",
                "message": f"Combined quantity for {did} exceeds {settings.max_item_quantity}.",
                "details": {"dish_id": did},
                "retryable": False,
            }

    profile = user.profile
    cart = _get_or_create_cart(db, user, lock=True)
    policy = compute_effective_policy(profile, cart)

    dishes_found = db.scalars(
        select(Dish).options(selectinload(Dish.restaurant)).where(Dish.id.in_(list(merged_qty.keys())))
    ).all()
    by_id = {d.id: d for d in dishes_found}
    missing = [did for did in merged_qty if did not in by_id or by_id[did].restaurant is None]
    if missing:
        db.rollback()
        return {
            "ok": False,
            "code": "NOT_FOUND",
            "message": f"Dish(es) not found in catalogue: {', '.join(missing)}.",
            "details": {"missing_dish_ids": missing},
            "retryable": False,
        }

    rest_ids = {by_id[did].restaurant_id for did in merged_qty}
    if len(rest_ids) > 1:
        db.rollback()
        return {
            "ok": False,
            "code": "CART_RESTAURANT_CONFLICT",
            "message": "All dishes in a meal plan applied to cart must come from a single restaurant.",
            "details": {"restaurant_ids": sorted(rest_ids)},
            "retryable": False,
        }

    target_rest = by_id[next(iter(merged_qty))].restaurant
    assert target_rest is not None
    avail_err = check_restaurant_available(target_rest, profile.city, now_utc)
    if avail_err is not None:
        db.rollback()
        return avail_err

    proposed: list[tuple[Dish, int]] = []
    if not replace_existing and cart.items:
        if cart.restaurant_id and cart.restaurant_id != target_rest.id:
            db.rollback()
            return {
                "ok": False,
                "code": "CART_RESTAURANT_CONFLICT",
                "message": "Existing cart belongs to a different restaurant. Choose replace_existing=true to switch cleanly.",
                "details": {"current_restaurant_id": cart.restaurant_id, "requested_restaurant_id": target_rest.id},
                "retryable": False,
            }
        existing_map = {ci.dish_id: (ci.dish, ci.quantity) for ci in cart.items if ci.dish is not None}
        for did, q in merged_qty.items():
            if did in existing_map:
                existing_map[did] = (existing_map[did][0], existing_map[did][1] + q)
            else:
                existing_map[did] = (by_id[did], q)
        proposed = list(existing_map.values())
    else:
        proposed = [(by_id[did], q) for did, q in merged_qty.items()]

    for d, _q in proposed:
        err = check_dish_safety(d, policy)
        if err is not None:
            db.rollback()
            return err

    tot_err = _validate_resulting_cart_totals(profile, target_rest, policy, proposed)
    if tot_err is not None:
        db.rollback()
        return tot_err

    # All validations passed — apply atomically inside one transaction
    if replace_existing:
        for ci in list(cart.items):
            db.delete(ci)
        db.flush()
        for d, q in proposed:
            db.add(CartItem(cart_id=cart.id, dish_id=d.id, quantity=q))
    else:
        existing_rows = {ci.dish_id: ci for ci in cart.items}
        for d, q in proposed:
            if d.id in existing_rows:
                existing_rows[d.id].quantity = q
            else:
                db.add(CartItem(cart_id=cart.id, dish_id=d.id, quantity=q))

    cart.restaurant_id = target_rest.id
    cart.version += 1
    cart.updated_at = utcnow()
    _invalidate_cart_confirmations(db, cart.id, utcnow())
    db.commit()
    return build_cart_view(db, user, now_utc)


def list_nearby_restaurants_service(
    db: Session,
    user: User,
    *,
    limit: int = 8,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Return open restaurants in user's city sorted by simulated haversine distance (no user coordinates leaked)."""
    profile = user.profile
    cart = _get_or_create_cart(db, user)
    policy = compute_effective_policy(profile, cart)
    restaurants = _load_city_catalogue(db, profile.city)

    rows: list[tuple[float, int, float, str, dict[str, Any]]] = []
    for rest in restaurants:
        if check_restaurant_available(rest, profile.city, now_utc) is not None:
            continue
        safe_dishes = [d for d in rest.dishes if check_dish_safety(d, policy) is None]
        if not safe_dishes:
            continue
        min_prep = min(d.prep_minutes for d in safe_dishes)
        dist_km, travel_mins, eta_mins = compute_eta_minutes(profile, rest, min_prep)
        rows.append(
            (
                dist_km,
                eta_mins,
                -rest.rating,
                rest.id,
                {
                    "restaurant_id": rest.id,
                    "name": rest.name,
                    "cuisine": rest.cuisine,
                    "rating": rest.rating,
                    "price_band": rest.price_band,
                    "distance_km": dist_km,
                    "travel_minutes": travel_mins,
                    "eta_minutes": eta_mins,
                    "safe_dish_count": len(safe_dishes),
                    "min_safe_price": min(d.price for d in safe_dishes),
                },
            )
        )
    rows.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
    bounded = max(1, min(int(limit or 8), 20))
    return {
        "ok": True,
        "city": profile.city,
        "delivery_address": profile.address,
        "count": min(len(rows), bounded),
        "restaurants": [r[4] for r in rows[:bounded]],
        "eta_disclaimer": "Distances and ETAs are simulated from catalogue coordinates and road-speed estimates, not real-time courier telemetry.",
    }


def _compute_canonical_snapshot(
    profile: Profile,
    cart: Cart,
    restaurant: Restaurant,
    policy: EffectivePolicy,
) -> tuple[dict[str, Any], str]:
    items = sorted(
        [
            {
                "dish_id": ci.dish.id,
                "name": ci.dish.name,
                "unit_price": int(ci.dish.price),
                "quantity": int(ci.quantity),
                "line_total": int(ci.dish.price) * int(ci.quantity),
            }
            for ci in cart.items
            if ci.dish is not None
        ],
        key=lambda x: x["dish_id"],
    )
    total = sum(i["line_total"] for i in items)
    max_prep = max((int(ci.dish.prep_minutes) for ci in cart.items if ci.dish is not None), default=15)
    dist_km, _, eta_minutes = compute_eta_minutes(profile, restaurant, max_prep)
    snapshot = {
        "user_id": profile.user_id,
        "cart_id": cart.id,
        "cart_version": cart.version,
        "profile_version": profile.version,
        "restaurant_id": restaurant.id,
        "restaurant_name": restaurant.name,
        "city": profile.city,
        "delivery_address": profile.address,
        "items": items,
        "total_amount": total,
        "eta_minutes": eta_minutes,
        "distance_km": dist_km,
        "constraints": {
            "diet": policy.diet_label,
            "excluded_allergens": sorted(policy.excluded_allergens),
            "effective_budget": policy.effective_budget,
            "max_eta_minutes": policy.max_eta_minutes,
        },
    }
    canonical_bytes = json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(canonical_bytes).hexdigest()
    return snapshot, digest


def preview_order_service(
    db: Session,
    user: User,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    now = now_utc or utcnow()
    settings = get_settings()
    profile = user.profile
    cart = _get_or_create_cart(db, user, lock=True)

    if not cart.items or cart.restaurant is None:
        return {
            "ok": False,
            "code": "EMPTY_CART",
            "message": "Your cart is empty. Add at least one dish before previewing an order.",
            "details": {},
            "retryable": False,
        }

    policy = compute_effective_policy(profile, cart)
    avail_err = check_restaurant_available(cart.restaurant, profile.city, now)
    if avail_err is not None:
        return avail_err

    proposed: list[tuple[Dish, int]] = []
    for ci in cart.items:
        err = check_dish_safety(ci.dish, policy)
        if err is not None:
            return err
        proposed.append((ci.dish, ci.quantity))

    tot_err = _validate_resulting_cart_totals(profile, cart.restaurant, policy, proposed)
    if tot_err is not None:
        return tot_err

    snapshot, snap_hash = _compute_canonical_snapshot(profile, cart, cart.restaurant, policy)
    total = int(snapshot["total_amount"])
    requires_high_value = total > settings.high_value_threshold_inr
    expires_at = now + timedelta(seconds=settings.confirmation_ttl_seconds)

    # Fresh preview supersedes earlier previews for this cart
    _invalidate_cart_confirmations(db, cart.id, now)

    confirmation_id = f"conf_{secrets.token_urlsafe(24)}"
    conf = Confirmation(
        id=confirmation_id,
        user_id=user.id,
        cart_id=cart.id,
        cart_version=cart.version,
        profile_version=profile.version,
        snapshot_hash=snap_hash,
        snapshot_json=snapshot,
        total_amount=total,
        requires_high_value_ack=requires_high_value,
        expires_at=expires_at,
        created_at=now,
    )
    db.add(conf)
    db.commit()

    return {
        "ok": True,
        "confirmation_id": confirmation_id,
        "expires_at": expires_at.isoformat(),
        "expires_in_seconds": settings.confirmation_ttl_seconds,
        "requires_high_value_ack": requires_high_value,
        "high_value_threshold": settings.high_value_threshold_inr,
        "high_value_warning": (
            f"This order totals ₹{total}, which exceeds ₹{settings.high_value_threshold_inr}. "
            "A second explicit high-value acknowledgement is required before placing."
            if requires_high_value
            else None
        ),
        "preview": snapshot,
        "safety_checks": {
            "diet_verified": policy.diet_label,
            "excluded_allergens": sorted(policy.excluded_allergens),
            "budget_verified": f"₹{total} / ₹{policy.effective_budget}",
            "restaurant_open": True,
            "allergen_note": ALLERGEN_DISCLAIMER,
        },
    }


SIMULATION_STAGES: tuple[tuple[str, str, float], ...] = (
    ("PLACED", "Order Placed", 0.0),
    ("ACCEPTED", "Restaurant Accepted", 0.05),       # 15s at 300s duration
    ("PREPARING", "Preparing Food", 0.15),           # 45s at 300s duration
    ("OUT_FOR_DELIVERY", "Out for Delivery", 0.60),  # 180s at 300s duration
    ("DELIVERED", "Delivered", 1.0),                 # 300s at 300s duration
)

CANCELLABLE_STATUSES: frozenset[str] = frozenset({"PLACED", "ACCEPTED"})


def compute_simulated_order_state(
    order: Order,
    now_utc: datetime | None = None,
) -> tuple[str, list[dict[str, Any]]]:
    """Derive current order lifecycle state purely from persisted placed_at timestamp."""
    now = _ensure_utc(now_utc or utcnow())
    placed = _ensure_utc(order.placed_at)
    duration = max(10, int(order.simulation_duration_seconds or get_settings().simulation_duration_seconds))

    if order.status == "CANCELLED":
        timeline = [
            {
                "status": "PLACED",
                "label": "Order Placed",
                "reached": True,
                "timestamp": placed.isoformat(),
            },
            {
                "status": "CANCELLED",
                "label": "Order Cancelled",
                "reached": True,
                "timestamp": _ensure_utc(order.cancelled_at or now).isoformat(),
            },
        ]
        return "CANCELLED", timeline

    elapsed = max(0.0, (now - placed).total_seconds())
    current_status = "PLACED"
    timeline: list[dict[str, Any]] = []
    for stage, label, frac in SIMULATION_STAGES:
        threshold_sec = round(duration * frac)
        stage_ts = placed + timedelta(seconds=threshold_sec)
        reached = elapsed >= threshold_sec
        if reached:
            current_status = stage
        timeline.append(
            {
                "status": stage,
                "label": label,
                "reached": reached,
                "timestamp": stage_ts.isoformat() if reached else None,
                "scheduled_at": stage_ts.isoformat(),
            }
        )
    return current_status, timeline


def format_order_response(order: Order, now_utc: datetime | None = None) -> dict[str, Any]:
    current_status, timeline = compute_simulated_order_state(order, now_utc)
    return {
        "order_id": order.id,
        "confirmation_id": order.confirmation_id,
        "restaurant_id": order.restaurant_id,
        "restaurant_name": order.restaurant_name,
        "status": current_status,
        "cancellable": current_status in CANCELLABLE_STATUSES,
        "total_amount": order.total_amount,
        "delivery_address": order.delivery_address,
        "catalogue_eta_minutes": order.eta_minutes,
        "placed_at": _ensure_utc(order.placed_at).isoformat(),
        "cancelled_at": _ensure_utc(order.cancelled_at).isoformat() if order.cancelled_at else None,
        "items": [
            {
                "dish_id": it.dish_id,
                "name": it.dish_name,
                "unit_price": it.unit_price,
                "quantity": it.quantity,
                "line_total": it.line_total,
            }
            for it in order.items
        ],
        "timeline": timeline,
        "decision_receipt": dict(getattr(order, "decision_receipt_json", None) or {}),
        "simulation_note": (
            f"Accelerated {order.simulation_duration_seconds}s simulated order progression "
            "(separate from catalogue delivery ETA estimate; no real kitchen or delivery partner)."
        ),
    }


def place_order_service(
    db: Session,
    user: User,
    confirmation_id: str,
    *,
    acknowledge_high_value: bool = False,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """ConfirmLock atomic order placement with ownership, expiry, snapshot, policy, high-value & replay checks."""
    now = _ensure_utc(now_utc or utcnow())
    settings = get_settings()

    if not confirmation_id or not confirmation_id.strip():
        return {
            "ok": False,
            "code": "CONFIRMATION_REQUIRED",
            "message": "A valid confirmation_id from preview_order is required before placing an order.",
            "details": {},
            "retryable": False,
        }

    cid = confirmation_id.strip()

    # Lock confirmation row when on PostgreSQL to prevent concurrent race conditions
    conf_stmt = select(Confirmation).where(Confirmation.id == cid)
    if is_postgres(db):
        conf_stmt = conf_stmt.with_for_update()
    conf = db.scalar(conf_stmt)

    # Ownership check without leaking existence of another user's confirmation
    if conf is None or conf.user_id != user.id:
        metrics.inc("confirmation_rejections_total")
        return {
            "ok": False,
            "code": "CONFIRMATION_INVALID",
            "message": "Invalid or unrecognized confirmation ID. Please generate a fresh order preview.",
            "details": {},
            "retryable": False,
        }

    # Idempotent replay / network retry recovery for same owner
    if conf.consumed_at is not None and conf.order_id is not None:
        existing_order = db.scalar(
            select(Order).options(selectinload(Order.items)).where(Order.id == conf.order_id, Order.user_id == user.id)
        )
        if existing_order is not None:
            current_status, _ = compute_simulated_order_state(existing_order, now)
            if existing_order.status != current_status and existing_order.status != "CANCELLED":
                existing_order.status = current_status
                db.commit()
            metrics.inc("idempotent_replays_total")
            return {
                "ok": True,
                "idempotent_replay": True,
                "order": format_order_response(existing_order, now),
            }

    if conf.invalidated_at is not None:
        metrics.inc("confirmation_rejections_total")
        return {
            "ok": False,
            "code": "CONFIRMATION_STALE",
            "message": "This preview is no longer valid because your cart or preferences changed. Please preview again.",
            "details": {},
            "retryable": False,
        }

    if now >= _ensure_utc(conf.expires_at):
        metrics.inc("confirmation_rejections_total")
        return {
            "ok": False,
            "code": "CONFIRMATION_EXPIRED",
            "message": "This order preview has expired (5-minute validity). Please generate a fresh preview.",
            "details": {"expired_at": _ensure_utc(conf.expires_at).isoformat()},
            "retryable": False,
        }

    # Lock profile & cart and verify versions + live snapshot hash + current policies
    profile_stmt = select(Profile).where(Profile.user_id == user.id)
    if is_postgres(db):
        profile_stmt = profile_stmt.with_for_update()
    profile = db.scalar(profile_stmt)
    assert profile is not None

    cart = _get_or_create_cart(db, user, lock=True)

    if cart.id != conf.cart_id or cart.version != conf.cart_version or profile.version != conf.profile_version:
        return {
            "ok": False,
            "code": "CONFIRMATION_STALE",
            "message": "Your cart or profile changed after previewing. Please create a new preview.",
            "details": {
                "expected_cart_version": conf.cart_version,
                "current_cart_version": cart.version,
                "expected_profile_version": conf.profile_version,
                "current_profile_version": profile.version,
            },
            "retryable": False,
        }

    if not cart.items or cart.restaurant is None:
        return {
            "ok": False,
            "code": "CONFIRMATION_STALE",
            "message": "Cart is empty or changed since preview.",
            "details": {},
            "retryable": False,
        }

    policy = compute_effective_policy(profile, cart)
    avail_err = check_restaurant_available(cart.restaurant, profile.city, now)
    if avail_err is not None:
        return avail_err

    proposed: list[tuple[Dish, int]] = []
    for ci in cart.items:
        err = check_dish_safety(ci.dish, policy)
        if err is not None:
            return err
        proposed.append((ci.dish, ci.quantity))

    tot_err = _validate_resulting_cart_totals(profile, cart.restaurant, policy, proposed)
    if tot_err is not None:
        return tot_err

    live_snapshot, live_hash = _compute_canonical_snapshot(profile, cart, cart.restaurant, policy)
    if live_hash != conf.snapshot_hash or int(live_snapshot["total_amount"]) != int(conf.total_amount):
        return {
            "ok": False,
            "code": "CONFIRMATION_STALE",
            "message": "Cart items, prices, address, or constraints changed since preview. Please preview again.",
            "details": {},
            "retryable": False,
        }

    if conf.requires_high_value_ack and not acknowledge_high_value:
        return {
            "ok": False,
            "code": "HIGH_VALUE_ACK_REQUIRED",
            "message": (
                f"Order total ₹{conf.total_amount} exceeds ₹{settings.high_value_threshold_inr}. "
                "Explicit high-value acknowledgement is required before placing this order."
            ),
            "details": {
                "total_amount": conf.total_amount,
                "threshold": settings.high_value_threshold_inr,
            },
            "retryable": False,
        }

    # Build evidence-backed Order Decision Receipt from actual validated transaction state
    order_id = f"ORD-{secrets.token_hex(4).upper()}"
    declared_item_allergens = sorted(
        {a for d, _q in proposed for a in (d.allergens or [])}
    )
    trust_summary = summarize_trust_for_dishes(
        [d for d, _q in proposed],
        excluded_allergens=policy.excluded_allergens,
    )
    decision_receipt = {
        "verified_at": now.isoformat(),
        "order_type": "individual",
        "user_profile_check": {
            "passed": True,
            "city": profile.city,
            "profile_diet": profile.diet,
            "profile_version": profile.version,
        },
        "dietary_check": {
            "passed": True,
            "effective_diet": policy.diet_label,
            "items_checked": len(proposed),
        },
        "allergen_check": {
            "passed": True,
            "excluded_allergens": sorted(policy.excluded_allergens),
            "declared_item_allergens": declared_item_allergens,
            "provenance": trust_summary["provenance"],
            "provenance_label": trust_summary["provenance_label"],
            "message": trust_summary["message"],
            "disclaimer": ALLERGEN_DISCLAIMER,
        },
        "budget_check": {
            "passed": True,
            "server_total_inr": int(live_snapshot["total_amount"]),
            "effective_budget_inr": policy.effective_budget,
            "budget_override_active": policy.budget_override_active,
        },
        "availability_check": {
            "passed": True,
            "restaurant_id": cart.restaurant.id,
            "restaurant_name": cart.restaurant.name,
            "is_open": bool(cart.restaurant.is_open),
            "open_hours": cart.restaurant.open_hours,
        },
        "cart_snapshot_check": {
            "passed": True,
            "cart_version": cart.version,
            "snapshot_hash_prefix": live_hash[:12],
            "item_count": sum(int(q) for _, q in proposed),
        },
        "confirmation_check": {
            "passed": True,
            "confirmation_id_prefix": conf.id[:16],
            "single_use_consumed": True,
            "expires_at": _ensure_utc(conf.expires_at).isoformat(),
        },
        "high_value_check": {
            "required": bool(conf.requires_high_value_ack),
            "threshold_inr": settings.high_value_threshold_inr,
            "acknowledged": bool(acknowledge_high_value) if conf.requires_high_value_ack else False,
        },
        "transaction_check": {
            "passed": True,
            "order_id": order_id,
            "atomic_commit": True,
        },
    }

    # Atomic order creation + confirmation consumption + cart reset
    order = Order(
        id=order_id,
        user_id=user.id,
        confirmation_id=conf.id,
        restaurant_id=cart.restaurant.id,
        restaurant_name=cart.restaurant.name,
        total_amount=int(live_snapshot["total_amount"]),
        delivery_address=str(live_snapshot["delivery_address"]),
        eta_minutes=int(live_snapshot["eta_minutes"]),
        status="PLACED",
        placed_at=now,
        simulation_duration_seconds=settings.simulation_duration_seconds,
        decision_receipt_json=decision_receipt,
    )
    db.add(order)
    db.flush()

    for it in live_snapshot["items"]:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=it["dish_id"],
                dish_name=it["name"],
                unit_price=int(it["unit_price"]),
                quantity=int(it["quantity"]),
                line_total=int(it["line_total"]),
            )
        )

    conf.consumed_at = now
    conf.order_id = order.id

    # Clear cart and reset cart-scoped temporary constraints (durable profile allergies remain on Profile!)
    for ci in list(cart.items):
        db.delete(ci)
    cart.restaurant_id = None
    cart.restrictions = {}
    cart.version += 1
    cart.updated_at = now

    try:
        db.commit()
    except IntegrityError:
        # Concurrent race hit unique constraint on orders.confirmation_id — reconcile safely
        db.rollback()
        existing = db.scalar(
            select(Order).options(selectinload(Order.items)).where(Order.confirmation_id == cid, Order.user_id == user.id)
        )
        if existing is not None:
            return {
                "ok": True,
                "idempotent_replay": True,
                "order": format_order_response(existing, now),
            }
        raise

    created = db.scalar(select(Order).options(selectinload(Order.items)).where(Order.id == order_id))
    assert created is not None
    return {
        "ok": True,
        "idempotent_replay": False,
        "order": format_order_response(created, now),
    }


def track_order_service(
    db: Session,
    user: User,
    order_id: str,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    now = _ensure_utc(now_utc or utcnow())
    order = db.scalar(
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.id == order_id.strip(), Order.user_id == user.id)
    )
    if order is None:
        return {
            "ok": False,
            "code": "NOT_FOUND",
            "message": f"Order '{order_id}' was not found.",
            "details": {},
            "retryable": False,
        }
    current_status, _ = compute_simulated_order_state(order, now)
    if order.status != current_status and order.status != "CANCELLED":
        order.status = current_status
        db.commit()
    return {"ok": True, "order": format_order_response(order, now)}


def list_orders_service(
    db: Session,
    user: User,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    now = _ensure_utc(now_utc or utcnow())
    orders = db.scalars(
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.user_id == user.id)
        .order_by(Order.placed_at.desc())
        .limit(50)
    ).all()
    dirty = False
    out = []
    for o in orders:
        st, _ = compute_simulated_order_state(o, now)
        if o.status != st and o.status != "CANCELLED":
            o.status = st
            dirty = True
        out.append(format_order_response(o, now))
    if dirty:
        db.commit()
    return {"ok": True, "orders": out}


def cancel_order_service(
    db: Session,
    user: User,
    order_id: str,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    now = _ensure_utc(now_utc or utcnow())
    stmt = (
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.id == order_id.strip(), Order.user_id == user.id)
    )
    if is_postgres(db):
        stmt = stmt.with_for_update()
    order = db.scalar(stmt)
    if order is None:
        return {
            "ok": False,
            "code": "NOT_FOUND",
            "message": f"Order '{order_id}' was not found.",
            "details": {},
            "retryable": False,
        }

    if order.status == "CANCELLED":
        return {"ok": True, "order": format_order_response(order, now)}

    current_status, _ = compute_simulated_order_state(order, now)
    if current_status not in CANCELLABLE_STATUSES:
        if order.status != current_status:
            order.status = current_status
            db.commit()
        return {
            "ok": False,
            "code": "ORDER_NOT_CANCELLABLE",
            "message": f"Order {order.id} is already {current_status} and can no longer be cancelled (cancellation is only allowed before PREPARING).",
            "details": {"order_id": order.id, "status": current_status},
            "retryable": False,
        }

    order.status = "CANCELLED"
    order.cancelled_at = now
    db.commit()
    return {"ok": True, "order": format_order_response(order, now)}
