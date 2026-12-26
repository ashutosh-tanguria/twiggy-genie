"""Genie Trust — ingredient provenance & allergen uncertainty assessment.

Distinguishes clearly between:
- `catalogue_declared`: attributes declared in the competition dataset.
- `merchant_verified`: only used when genuine merchant verification exists (none in simulated dataset).
- `unknown`: missing/null allergen metadata or user allergen outside the 7 catalogue-tracked allergens.
- `conflicting`: dish name indicates a likely allergen omitted from declared catalogue allergens.

Never alters original dataset records. Fails safely when relevant allergy info is unknown or conflicting.
Never makes medical or nutritional claims.
"""

from __future__ import annotations

import re
from typing import Any

from backend.app.config import CANONICAL_ALLERGENS

TRUST_STANDARD_MESSAGE = "No conflicting allergens are declared in the supplied catalogue."
TRUST_PROVENANCE_DISCLAIMER = (
    "Allergen and dietary attributes come from supplied catalogue declarations, not independent "
    "merchant or kitchen cross-contamination verification."
)

# Conservative lexical indicators used ONLY to flag potential conflicts (never to relax declared allergens)
_NAME_ALLERGEN_HINTS: dict[str, tuple[str, ...]] = {
    "peanut": ("peanut", "groundnut", "moongfali", "shengdana"),
    "tree_nut": ("cashew", "kaju", "almond", "badam", "pistachio", "pista", "walnut", "hazelnut", "nutty"),
    "dairy": ("paneer", "butter", "ghee", "cheese", "cream", "malai", "makhani", "dahi", "curd", "lassi", "kulfi", "rabri", "milk"),
    "egg": ("egg", "omelette", "omlette", "bhurji", "anda", "frittata"),
    "shellfish": ("prawn", "shrimp", "crab", "lobster", "jhinga", "shellfish"),
    "soy": ("tofu", "soya", "soy "),
    "gluten": ("naan", "roti", "paratha", "kulcha", "chapati", "noodle", "pasta", "pizza", "bread", "puri", "bhatura", "samosa"),
}


def assess_dish_trust(
    dish: Any,
    *,
    excluded_allergens: set[str] | list[str] | None = None,
    unknown_user_allergens: list[str] | None = None,
) -> dict[str, Any]:
    """Assess provenance and potential uncertainty/conflict for a single dish without altering dataset records."""
    raw_allergens = getattr(dish, "allergens", None)
    dish_name = str(getattr(dish, "name", "") or "")
    dish_name_low = dish_name.lower()
    excluded = {str(a).lower() for a in (excluded_allergens or [])}
    extra_unknown = [str(a).strip().lower() for a in (unknown_user_allergens or []) if str(a).strip()]

    # Case 1: Missing allergen metadata altogether -> unknown (fail-safe block)
    if raw_allergens is None or not isinstance(raw_allergens, (list, tuple)):
        return {
            "provenance": "unknown",
            "provenance_label": "Unknown metadata",
            "safe_to_order": False,
            "has_uncertainty": True,
            "conflicting_hints": [],
            "declared_allergens": [],
            "message": (
                f"Allergen information for {dish_name} is missing or unknown in the catalogue. "
                "Blocked safely rather than assuming compatibility."
            ),
            "disclaimer": TRUST_PROVENANCE_DISCLAIMER,
        }

    declared = sorted({str(a).lower() for a in raw_allergens})
    declared_set = set(declared)

    # Check lexical conflict hints (dish name suggests an allergen absent from declared allergens)
    suspected_undeclared: list[str] = []
    for allergen, keywords in _NAME_ALLERGEN_HINTS.items():
        if allergen in declared_set:
            continue
        if any(re.search(rf"\b{re.escape(kw.strip())}\b", dish_name_low) for kw in keywords):
            suspected_undeclared.append(allergen)

    # Case 2: Relevant conflict with user's excluded allergens -> conflicting (fail-safe warning/block)
    relevant_conflicts = sorted(set(suspected_undeclared) & excluded)
    if relevant_conflicts:
        return {
            "provenance": "conflicting",
            "provenance_label": "Conflicting catalogue info",
            "safe_to_order": False,
            "has_uncertainty": True,
            "conflicting_hints": relevant_conflicts,
            "declared_allergens": declared,
            "message": (
                f"{dish_name} does not list {', '.join(relevant_conflicts)} in catalogue metadata, "
                "but its name suggests possible presence. Failing safely instead of claiming compatibility."
            ),
            "disclaimer": TRUST_PROVENANCE_DISCLAIMER,
        }

    # Case 3: User declared an allergen outside the 7 canonical dataset fields -> unknown for that allergen
    untracked_user_allergens = [a for a in extra_unknown if a not in CANONICAL_ALLERGENS]
    if untracked_user_allergens:
        return {
            "provenance": "unknown",
            "provenance_label": "Unverified allergen",
            "safe_to_order": False,
            "has_uncertainty": True,
            "conflicting_hints": untracked_user_allergens,
            "declared_allergens": declared,
            "message": (
                f"The supplied catalogue only tracks {', '.join(CANONICAL_ALLERGENS)} and cannot verify "
                f"safety for {', '.join(untracked_user_allergens)}."
            ),
            "disclaimer": TRUST_PROVENANCE_DISCLAIMER,
        }

    # Case 4: Standard catalogue-declared info (note non-blocking general hints if any)
    declared_conflicts = sorted(declared_set & excluded)
    if declared_conflicts:
        return {
            "provenance": "catalogue_declared",
            "provenance_label": "Catalogue-declared",
            "safe_to_order": False,
            "has_uncertainty": False,
            "conflicting_hints": declared_conflicts,
            "declared_allergens": declared,
            "message": f"Catalogue declares allergen(s): {', '.join(declared_conflicts)}.",
            "disclaimer": TRUST_PROVENANCE_DISCLAIMER,
        }

    warning: str | None = None
    if suspected_undeclared:
        warning = (
            f"Note: Dish name may imply {', '.join(sorted(suspected_undeclared))} beyond declared catalogue tags."
        )

    return {
        "provenance": "catalogue_declared",
        "provenance_label": "Catalogue-declared",
        "safe_to_order": True,
        "has_uncertainty": bool(suspected_undeclared),
        "conflicting_hints": sorted(suspected_undeclared),
        "declared_allergens": declared,
        "message": TRUST_STANDARD_MESSAGE,
        "warning": warning,
        "disclaimer": TRUST_PROVENANCE_DISCLAIMER,
    }


def summarize_trust_for_dishes(
    dishes: list[Any],
    *,
    excluded_allergens: set[str] | list[str] | None = None,
    unknown_user_allergens: list[str] | None = None,
) -> dict[str, Any]:
    """Build concise trust summary for cart reviews, meal plans, and Order Decision Receipts."""
    assessments = [
        assess_dish_trust(
            d,
            excluded_allergens=excluded_allergens,
            unknown_user_allergens=unknown_user_allergens,
        )
        for d in dishes
    ]
    if any(a["provenance"] == "conflicting" for a in assessments):
        overall = "conflicting"
    elif any(a["provenance"] == "unknown" for a in assessments):
        overall = "unknown"
    else:
        overall = "catalogue_declared"

    warnings = [a["warning"] for a in assessments if a.get("warning")]
    return {
        "provenance": overall,
        "provenance_label": {
            "catalogue_declared": "Catalogue-declared",
            "merchant_verified": "Merchant-verified",
            "unknown": "Unknown info",
            "conflicting": "Conflicting info",
        }[overall],
        "safe_to_order": all(a["safe_to_order"] for a in assessments),
        "message": (
            TRUST_STANDARD_MESSAGE
            if overall == "catalogue_declared"
            else next((a["message"] for a in assessments if not a["safe_to_order"]), TRUST_STANDARD_MESSAGE)
        ),
        "warnings": warnings[:3],
        "disclaimer": TRUST_PROVENANCE_DISCLAIMER,
        "tracked_allergens": list(CANONICAL_ALLERGENS),
    }
