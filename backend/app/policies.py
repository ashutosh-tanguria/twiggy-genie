from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, time, timedelta, timezone
from typing import Any

from backend.app.config import (
    ALLERGEN_ALIASES,
    CANONICAL_ALLERGENS,
    SUPPORTED_DIETS,
    get_settings,
)
from backend.app.models import Cart, Dish, Profile, Restaurant

IST = timezone(timedelta(hours=5, minutes=30))

ALLERGEN_DISCLAIMER = (
    "No conflicting declared allergens in the supplied catalogue "
    "(catalogue metadata only; does not guarantee absence of kitchen cross-contact)."
)


@dataclass
class EffectivePolicy:
    city: str
    allowed_veg_types: set[str]
    jain_required: bool
    excluded_allergens: set[str]
    effective_budget: int
    profile_budget: int
    max_eta_minutes: int | None
    diet_label: str
    budget_override_active: bool = False


def diet_to_rules(diet: str) -> tuple[set[str], bool]:
    d = diet.strip().lower()
    if d == "veg":
        return {"veg"}, False
    if d == "jain":
        return {"veg"}, True
    if d == "eggetarian":
        return {"veg", "egg"}, False
    if d == "nonveg":
        return {"veg", "egg", "nonveg"}, False
    raise ValueError(f"Unsupported diet: {diet}")


def rules_to_diet_label(allowed_veg_types: set[str], jain_required: bool) -> str:
    if jain_required:
        return "jain"
    if allowed_veg_types == {"veg"}:
        return "veg"
    if allowed_veg_types == {"veg", "egg"}:
        return "eggetarian"
    return "nonveg"


def normalize_allergen_token(raw: str) -> str | None:
    key = raw.strip().lower().replace("-", "_")
    if key in ALLERGEN_ALIASES:
        return ALLERGEN_ALIASES[key]
    spaced = key.replace("_", " ")
    if spaced in ALLERGEN_ALIASES:
        return ALLERGEN_ALIASES[spaced]
    return None


def compute_effective_policy(
    profile: Profile,
    cart: Cart | None = None,
    *,
    filter_diet: str | None = None,
    filter_allergens: list[str] | None = None,
    filter_max_budget: int | None = None,
    filter_max_eta: int | None = None,
) -> EffectivePolicy:
    """Compute strictest policy by intersecting diet, unioning allergens, and taking min caps.

    Tool arguments or session constraints may ONLY tighten safety rules, never weaken profile rules.
    Budget override only applies when explicitly stored via verified user action in cart.restrictions.
    """
    allowed_veg, jain_req = diet_to_rules(profile.diet)
    excluded: set[str] = set(profile.allergens or [])

    restrictions = (cart.restrictions if cart and isinstance(cart.restrictions, dict) else {}) or {}

    # 1. Apply persisted session diet tightening (intersection only)
    session_diet = restrictions.get("diet_override")
    if session_diet and session_diet in SUPPORTED_DIETS:
        s_veg, s_jain = diet_to_rules(session_diet)
        allowed_veg = allowed_veg & s_veg
        jain_req = jain_req or s_jain

    # 2. Apply tool filter diet tightening (intersection only)
    if filter_diet and filter_diet in SUPPORTED_DIETS:
        f_veg, f_jain = diet_to_rules(filter_diet)
        allowed_veg = allowed_veg & f_veg
        jain_req = jain_req or f_jain

    # Ensure allowed_veg never empties due to valid diet intersection (all diets include 'veg')
    if not allowed_veg:
        allowed_veg = {"veg"}

    # 3. Union allergens from profile + persisted cart restrictions + tool filter
    for a in restrictions.get("extra_allergens") or []:
        norm = normalize_allergen_token(str(a))
        if norm:
            excluded.add(norm)
    for a in filter_allergens or []:
        norm = normalize_allergen_token(str(a))
        if norm:
            excluded.add(norm)

    # 4. Budget: profile default is baseline; explicit user-approved override may raise it;
    #    explicit chat max_budget or tool filter may only tighten it.
    base_budget = int(profile.default_budget)
    override_active = False
    approved_override = restrictions.get("approved_budget_override")
    if isinstance(approved_override, int) and approved_override > base_budget:
        base_budget = approved_override
        override_active = True

    effective_budget = base_budget
    session_max_budget = restrictions.get("max_budget")
    if isinstance(session_max_budget, int) and session_max_budget > 0:
        effective_budget = min(effective_budget, session_max_budget)
    if isinstance(filter_max_budget, int) and filter_max_budget > 0:
        effective_budget = min(effective_budget, filter_max_budget)

    # 5. ETA cap: only tighten
    max_eta: int | None = None
    session_eta = restrictions.get("max_eta_minutes")
    if isinstance(session_eta, int) and session_eta > 0:
        max_eta = session_eta
    if isinstance(filter_max_eta, int) and filter_max_eta > 0:
        max_eta = filter_max_eta if max_eta is None else min(max_eta, filter_max_eta)

    return EffectivePolicy(
        city=profile.city,
        allowed_veg_types=allowed_veg,
        jain_required=jain_req,
        excluded_allergens=excluded,
        effective_budget=effective_budget,
        profile_budget=int(profile.default_budget),
        max_eta_minutes=max_eta,
        diet_label=rules_to_diet_label(allowed_veg, jain_req),
        budget_override_active=override_active,
    )


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r_earth = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r_earth * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def compute_travel_minutes(
    user_lat: float,
    user_lng: float,
    rest_lat: float,
    rest_lng: float,
) -> tuple[float, int]:
    settings = get_settings()
    dist_km = haversine_km(user_lat, user_lng, rest_lat, rest_lng)
    road_km = dist_km * settings.travel_road_factor
    travel_mins = max(1, math.ceil((road_km / settings.travel_speed_kmh) * 60.0))
    return round(dist_km, 2), travel_mins


def compute_eta_minutes(
    profile: Profile,
    restaurant: Restaurant,
    prep_minutes: int,
) -> tuple[float, int, int]:
    dist_km, travel_mins = compute_travel_minutes(
        profile.lat, profile.lng, restaurant.lat, restaurant.lng
    )
    return dist_km, travel_mins, int(prep_minutes) + travel_mins


def is_within_open_hours(open_hours: str, now_utc: datetime | None = None) -> bool:
    """Check HH:MM-HH:MM open hours in IST, supporting overnight ranges such as 18:00-02:00."""
    m = re.match(r"^\s*(\d{2}):(\d{2})\s*-\s*(\d{2}):(\d{2})\s*$", open_hours or "")
    if not m:
        return True
    sh, sm, eh, em = (int(x) for x in m.groups())
    start_t = time(sh, sm)
    end_t = time(eh, em)
    now_ist = (now_utc or datetime.now(UTC)).astimezone(IST).time()
    if start_t <= end_t:
        return start_t <= now_ist <= end_t
    # Overnight window (e.g., 18:00-02:00)
    return now_ist >= start_t or now_ist <= end_t


def check_restaurant_available(
    restaurant: Restaurant,
    profile_city: str,
    now_utc: datetime | None = None,
) -> dict[str, Any] | None:
    if restaurant.city.lower() != profile_city.lower():
        return {
            "ok": False,
            "code": "CITY_MISMATCH",
            "message": f"{restaurant.name} is in {restaurant.city}, outside your delivery city ({profile_city}).",
            "details": {"restaurant_city": restaurant.city, "profile_city": profile_city},
            "retryable": False,
        }
    if not restaurant.is_open:
        return {
            "ok": False,
            "code": "CLOSED_RESTAURANT",
            "message": f"{restaurant.name} is currently closed and not accepting orders.",
            "details": {"restaurant_id": restaurant.id, "is_open": False},
            "retryable": False,
        }
    if get_settings().enforce_open_hours and not is_within_open_hours(restaurant.open_hours, now_utc):
        return {
            "ok": False,
            "code": "CLOSED_RESTAURANT",
            "message": f"{restaurant.name} is outside its operating hours ({restaurant.open_hours} IST).",
            "details": {"restaurant_id": restaurant.id, "open_hours": restaurant.open_hours},
            "retryable": False,
        }
    return None


def check_dish_safety(dish: Dish, policy: EffectivePolicy) -> dict[str, Any] | None:
    """Deterministic SafeCart check on a single dish against effective policy."""
    if dish.veg_type not in {"veg", "egg", "nonveg"} or dish.allergens is None:
        return {
            "ok": False,
            "code": "MISSING_SAFETY_METADATA",
            "message": f"{dish.name} lacks verified dietary or allergen metadata and cannot be added safely.",
            "details": {"dish_id": dish.id},
            "retryable": False,
        }

    if dish.veg_type not in policy.allowed_veg_types:
        return {
            "ok": False,
            "code": "DIET_CONFLICT",
            "message": f"{dish.name} ({dish.veg_type}) conflicts with your {policy.diet_label} diet.",
            "details": {
                "dish_id": dish.id,
                "dish_veg_type": dish.veg_type,
                "policy_diet": policy.diet_label,
            },
            "retryable": False,
        }

    if policy.jain_required and not dish.jain_friendly:
        return {
            "ok": False,
            "code": "JAIN_CONFLICT",
            "message": f"{dish.name} is not marked Jain-friendly in the catalogue.",
            "details": {"dish_id": dish.id, "jain_friendly": False},
            "retryable": False,
        }

    dish_allergens = set(dish.allergens or [])
    conflicts = sorted(dish_allergens & policy.excluded_allergens)
    if conflicts:
        return {
            "ok": False,
            "code": "ALLERGEN_CONFLICT",
            "message": f"{dish.name} contains declared allergen(s): {', '.join(conflicts)}.",
            "details": {"dish_id": dish.id, "conflicting_allergens": conflicts},
            "retryable": False,
        }

    return None


@dataclass
class ExtractedConstraints:
    allergens: list[str] = field(default_factory=list)
    unknown_allergens: list[str] = field(default_factory=list)
    diet: str | None = None
    max_budget: int | None = None
    max_eta_minutes: int | None = None
    approved_budget_raise: int | None = None


_ALLERGEN_PATTERN_KEYS = sorted(ALLERGEN_ALIASES.keys(), key=len, reverse=True)
_ALLERGEN_REGEX = "|".join(re.escape(k) for k in _ALLERGEN_PATTERN_KEYS)

# Patterns that express exclusion or allergy in English and Hinglish (including compound 'X and/aur Y')
_EXCLUSION_PATTERNS = [
    re.compile(rf"\b(?:no|without|avoid|exclude|skip|bina|free of|zero)\s+({_ALLERGEN_REGEX})(?:\s*(?:,|and|or|aur|ya)\s*({_ALLERGEN_REGEX}))?\b", re.I),
    re.compile(rf"\b(?:({_ALLERGEN_REGEX})\s*(?:,|and|or|aur|ya)\s*)?({_ALLERGEN_REGEX})\s*(?:-|\s)?(?:free|allergy|allergic|nahi|nahin|mat|na ho|nahi chahiye|mat dalna)\b", re.I),
    re.compile(rf"\ballergic\s+to\s+({_ALLERGEN_REGEX})(?:\s*(?:,|and|or|aur|ya)\s*({_ALLERGEN_REGEX}))?\b", re.I),
    re.compile(rf"\b(?:({_ALLERGEN_REGEX})\s*(?:,|and|or|aur|ya)\s*)?({_ALLERGEN_REGEX})\s+se\s+allergy\b", re.I),
]

_UNKNOWN_ALLERGY_PATTERN = re.compile(
    r"\ballergic\s+to\s+([a-zA-Z]+(?:\s+[a-zA-Z]+)?)\b", re.I
)

_BUDGET_CAP_PATTERNS = [
    re.compile(r"\b(?:under|below|within|max|maximum|upto|up to|less than|budget(?:\s+of|\s+is)?)\s*(?:₹|rs\.?|inr)?\s*(\d{2,5})\b", re.I),
    re.compile(r"(?:₹|rs\.?)\s*(\d{2,5})\s*(?:ke\s+andar|tak|max|maximum|se\s+kam|or\s+less)\b", re.I),
    re.compile(r"\b(\d{2,5})\s*(?:rupees|rs|inr)?\s*(?:ke\s+andar|se\s+kam)\b", re.I),
]

_BUDGET_RAISE_PATTERNS = [
    re.compile(r"\b(?:increase|raise|set|update|bump|allow)\s+(?:my\s+)?(?:order\s+)?budget\s+(?:to|up to)\s*(?:₹|rs\.?|inr)?\s*(\d{3,5})\b", re.I),
    re.compile(r"\bbudget\s+(?:badha|increase)\s+(?:do|karo|to)\s*(?:₹|rs\.?|inr)?\s*(\d{3,5})\b", re.I),
]

_ETA_PATTERNS = [
    re.compile(r"\b(?:within|under|in|below|less than|max|arrive\s+in|deliver\s+in|ready\s+in)\s*(\d{1,3})\s*(?:min|mins|minute|minutes)\b", re.I),
    re.compile(r"\b(\d{1,3})\s*(?:min|mins|minute|minutes)\s*(?:ke\s+andar|mein|me|tak)\b", re.I),
]


def extract_user_constraints(text: str) -> ExtractedConstraints:
    """Deterministically extract explicit safety constraints from trusted user-originated text."""
    out = ExtractedConstraints()
    cleaned = text.strip()
    if not cleaned:
        return out

    found_allergens: set[str] = set()
    for pat in _EXCLUSION_PATTERNS:
        for match in pat.finditer(cleaned):
            for grp in match.groups():
                if not grp:
                    continue
                norm = normalize_allergen_token(grp)
                if norm:
                    found_allergens.add(norm)

    # Check if user stated an allergy outside the 7 canonical allergens
    for match in _UNKNOWN_ALLERGY_PATTERN.finditer(cleaned):
        candidate = match.group(1).strip().lower()
        first_word = candidate.split()[0]
        if normalize_allergen_token(candidate) is None and normalize_allergen_token(first_word) is None:
            if candidate not in {"food", "some", "certain", "anything"}:
                out.unknown_allergens.append(candidate)

    # Check Devanagari Hindi explicit allergy / exclusion phrases (Section 21)
    _hindi_allergens = {
        "मूंगफली": "peanut",
        "मुंगफली": "peanut",
        "काजू": "tree_nut",
        "बादाम": "tree_nut",
        "मेवा": "tree_nut",
        "दूध": "dairy",
        "पनीर": "dairy",
        "डेयरी": "dairy",
        "अंडा": "egg",
        "अंडे": "egg",
        "ग्लूटेन": "gluten",
        "गेहूं": "gluten",
        "सोया": "soy",
        "झींगा": "shellfish",
    }
    if any(neg in cleaned for neg in ("बिना", "नहीं", "मत", "एलर्जी", "ना हो", "बगैर")):
        for hi_word, canon in _hindi_allergens.items():
            if hi_word in cleaned:
                found_allergens.add(canon)

    out.allergens = sorted(found_allergens)

    # Explicit diet tightening (English, Hinglish & Hindi Devanagari)
    lower = cleaned.lower()
    if re.search(r"\b(?:jain|no\s+onion\s+(?:and\s+)?(?:no\s+)?garlic|bina\s+pyaz)\b", lower) or any(
        kw in cleaned for kw in ("जैन", "बिना प्याज", "बिना लहसुन")
    ):
        out.diet = "jain"
    elif re.search(
        r"\b(?:i\s+am\s+veg(?:etarian)?|i'm\s+veg(?:etarian)?|strictly\s+veg|pure\s+veg|only\s+veg|vegetarian\s+(?:food|meal|dinner|lunch|dish)|shakahari)\b",
        lower,
    ) or any(kw in cleaned for kw in ("शाकाहारी", "शुद्ध शाकाहारी", "सिर्फ वेज")):
        out.diet = "veg"

    # Explicit budget raise request
    for pat in _BUDGET_RAISE_PATTERNS:
        m = pat.search(cleaned)
        if m:
            val = int(m.group(1))
            if 50 <= val <= 100000:
                out.approved_budget_raise = val
                break

    # Explicit budget cap (only if not a budget raise sentence)
    if out.approved_budget_raise is None:
        caps: list[int] = []
        for pat in _BUDGET_CAP_PATTERNS:
            for m in pat.finditer(cleaned):
                val = int(m.group(1))
                # Avoid confusing "30 minutes" with budget if preceded by time words
                span_end = m.end()
                after = lower[span_end : span_end + 12]
                if re.match(r"^\s*(?:min|mins|minute|minutes|km|kg|items?|plates?|pieces?)\b", after):
                    continue
                if 50 <= val <= 50000:
                    caps.append(val)
        if caps:
            out.max_budget = min(caps)

    # Explicit ETA cap
    etas: list[int] = []
    for pat in _ETA_PATTERNS:
        for m in pat.finditer(cleaned):
            val = int(m.group(1))
            if 5 <= val <= 180:
                etas.append(val)
    if etas:
        out.max_eta_minutes = min(etas)

    return out


# Deterministic Yes Gate classifier — NEVER naive substring matching
_EXACT_YES_PHRASES: frozenset[str] = frozenset(
    {
        "yes",
        "yep",
        "yeah",
        "yup",
        "ok",
        "okay",
        "sure",
        "confirm",
        "confirmed",
        "confirm order",
        "confirm it",
        "confirm the order",
        "yes confirm",
        "yes confirm it",
        "yes confirm order",
        "yes please",
        "yes go ahead",
        "go ahead",
        "proceed",
        "place order",
        "place it",
        "place the order",
        "yes place order",
        "yes place it",
        "yes place the order",
        "order it",
        "yes order it",
        "approve",
        "approved",
        "haan",
        "han",
        "ha",
        "haanji",
        "hanji",
        "ji haan",
        "haan kar do",
        "kar do",
        "order kar do",
        "confirm kar do",
        "haan order kar do",
        "haan confirm kar do",
        "theek hai kar do",
        "theek hai order kar do",
        "bilkul kar do",
        "yes i acknowledge",
        "i acknowledge",
        "yes acknowledge",
        "yes i confirm",
        "i confirm",
        "confirm high value",
        "yes confirm high value",
        "हाँ",
        "हां",
        "जी हाँ",
        "हाँ कर दो",
        "ऑर्डर कर दो",
        "हाँ ऑर्डर कर दो",
        "कन्फर्म कर दो",
    }
)

_EXACT_NO_PHRASES: frozenset[str] = frozenset(
    {
        "no",
        "nope",
        "nah",
        "cancel",
        "don't order",
        "dont order",
        "do not order",
        "don't order yet",
        "dont order yet",
        "do not order yet",
        "not yet",
        "hold on",
        "don't place",
        "dont place",
        "stop",
        "wait",
        "nahi",
        "nahin",
        "abhi nahi",
        "abhi mat karo",
        "mat karo",
        "order mat karo",
        "ruko",
        "नहीं",
        "अभी नहीं",
        "मत करो",
        "ऑर्डर मत करो",
        "रुको",
    }
)


def classify_yes_gate_message(text: str) -> str:
    """Strictly classify whether a user message is an unambiguous approval of a pending preview.

    Returns: 'APPROVE' | 'REJECT' | 'OTHER'
    Rejects quoted text, negations, conditionals ('yes, but...'), edits ('yes, make it two'),
    questions ('yes?'), or anything outside the strict affirmative whitelist.
    """
    raw = text.strip()
    if not raw:
        return "OTHER"
    # Reject quoted text or questions immediately (allow contraction apostrophes like don't)
    if any(ch in raw for ch in ('"', "?", "`")) or re.search(r"(?:^|\s)'|'(?:\s|$)", raw):
        return "OTHER"
    # Normalize punctuation (keep only letters and spaces; reject digits/symbols like '2')
    if re.search(r"\d", raw):
        return "OTHER"
    normalized = re.sub(r"[.,!]+$", "", raw.lower())
    normalized = re.sub(r"[,;:\-]+", " ", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()

    if normalized in _EXACT_YES_PHRASES:
        return "APPROVE"
    if normalized in _EXACT_NO_PHRASES:
        return "REJECT"
    return "OTHER"


def canonical_allergens_list() -> list[str]:
    return list(CANONICAL_ALLERGENS)
