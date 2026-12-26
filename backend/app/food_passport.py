"""Genie Food Passport — portable, versioned 4-layer food preference system.

Distinguishes clearly between:
1. Hard safety restrictions (permanent diet & declared allergens — cannot be weakened by tools or silent import)
2. Explicit session constraints (persisted on active cart in PostgreSQL)
3. Learned soft preferences (derived from order history when personalization is enabled)
4. Contextual recommendations (IST meal period)

Security & privacy invariants:
- Exported JSON NEVER includes precise street addresses, coordinates, emails, user IDs,
  credentials, or access tokens.
- Importing a Food Passport NEVER silently weakens permanent diet or removes existing
  allergy protections — conflicts are surfaced explicitly and existing protections are retained.
- Safety-relevant updates increment `profile.version` + `profile.passport_version`, record
  a versioned snapshot, and invalidate stale order previews.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.auth import invalidate_pending_confirmations
from backend.app.config import CANONICAL_ALLERGENS, SUPPORTED_CITIES
from backend.app.models import Cart, FoodPassportSnapshot, Profile, User, utcnow
from backend.app.optimizer import get_contextual_meal_period
from backend.app.policies import diet_to_rules, rules_to_diet_label
from backend.app.preferences import compute_user_preferences
from backend.app.schemas import normalize_allergens, normalize_diet

PASSPORT_SCHEMA_VERSION = "twiggy.food_passport.v1"

# Strictness order for diet comparison (higher = stricter)
_DIET_STRICTNESS: dict[str, int] = {
    "nonveg": 0,
    "eggetarian": 1,
    "veg": 2,
    "jain": 3,
}

# Known cuisine keywords that commonly conflict with specific allergies/diets (advisory detection)
_ADVISORY_CUISINE_CONFLICTS: dict[str, set[str]] = {
    "seafood": {"shellfish"},
    "desserts": {"dairy"},
}


def detect_passport_conflicts(
    *,
    permanent_diet: str,
    declared_allergens: list[str],
    preferred_cuisines: list[str],
    session_restrictions: dict[str, Any],
    household_preferences: dict[str, Any],
) -> list[dict[str, str]]:
    """Detect conflicts across permanent safety rules, session constraints, cuisines, and household settings."""
    conflicts: list[dict[str, str]] = []
    allergen_set = set(declared_allergens)

    # Check preferred cuisines vs declared allergens (advisory, never blocks valid safe dishes)
    for c in preferred_cuisines:
        c_low = c.strip().lower()
        for key, risky_allergens in _ADVISORY_CUISINE_CONFLICTS.items():
            overlap = sorted(allergen_set & risky_allergens)
            if key in c_low and overlap:
                conflicts.append(
                    {
                        "code": "CUISINE_ALLERGEN_TENSION",
                        "severity": "advisory",
                        "message": (
                            f"Preferred cuisine '{c}' often includes {', '.join(overlap)}. "
                            "SafeCart will strictly exclude conflicting dishes automatically."
                        ),
                    }
                )

    # Check session diet vs permanent diet
    sess_diet = session_restrictions.get("diet_override")
    if sess_diet and sess_diet in _DIET_STRICTNESS:
        if _DIET_STRICTNESS[sess_diet] < _DIET_STRICTNESS.get(permanent_diet, 0):
            conflicts.append(
                {
                    "code": "SESSION_DIET_IGNORED",
                    "severity": "safety",
                    "message": (
                        f"Session diet '{sess_diet}' is looser than permanent '{permanent_diet}' diet; "
                        "permanent restriction always takes precedence."
                    ),
                }
            )

    # Check household member diet mismatch (informational for shared orders)
    hh_diet = household_preferences.get("shared_diet")
    if isinstance(hh_diet, str) and hh_diet in _DIET_STRICTNESS:
        if _DIET_STRICTNESS[hh_diet] < _DIET_STRICTNESS.get(permanent_diet, 0):
            conflicts.append(
                {
                    "code": "HOUSEHOLD_DIET_TENSION",
                    "severity": "safety",
                    "message": (
                        f"Household shared diet '{hh_diet}' cannot weaken your permanent '{permanent_diet}' rule; "
                        "shared orders always apply the stricter restriction."
                    ),
                }
            )

    return conflicts


def _portable_snapshot_payload(profile: Profile) -> dict[str, Any]:
    """Construct portable, PII-free Food Passport payload (NO address, lat/lng, email, or tokens)."""
    return {
        "schema_version": PASSPORT_SCHEMA_VERSION,
        "passport_version": int(getattr(profile, "passport_version", 1) or 1),
        "city": profile.city,
        "hard_safety_restrictions": {
            "permanent_diet": profile.diet,
            "declared_allergens": sorted(set(profile.allergens or [])),
        },
        "soft_preferences": {
            "preferred_cuisines": list(getattr(profile, "preferred_cuisines", None) or []),
            "preferred_spice_level": getattr(profile, "preferred_spice_level", None),
            "typical_budget_inr": int(profile.default_budget),
            "default_delivery_notes": str(getattr(profile, "delivery_notes", "") or ""),
            "personalization_consent": bool(getattr(profile, "personalization_enabled", True)),
            "household_preferences": dict(getattr(profile, "household_preferences", None) or {}),
        },
        "privacy_guarantee": (
            "Exported Food Passport excludes street addresses, GPS coordinates, email, "
            "passwords, session tokens, and payment information."
        ),
    }


def _record_snapshot(db: Session, user_id: str, profile: Profile, source: str) -> FoodPassportSnapshot:
    snap = FoodPassportSnapshot(
        user_id=user_id,
        version=int(getattr(profile, "passport_version", 1) or 1),
        source=source,
        snapshot_json=_portable_snapshot_payload(profile),
        created_at=utcnow(),
    )
    db.add(snap)
    return snap


def get_food_passport_service(db: Session, user: User) -> dict[str, Any]:
    """Return full 4-layer Food Passport view plus version history and detected conflicts."""
    p = user.profile
    cart = db.scalar(select(Cart).where(Cart.user_id == user.id))
    restrictions = dict(cart.restrictions or {}) if cart and isinstance(cart.restrictions, dict) else {}
    learned = compute_user_preferences(db, user)
    contextual = get_contextual_meal_period()

    conflicts = detect_passport_conflicts(
        permanent_diet=p.diet,
        declared_allergens=list(p.allergens or []),
        preferred_cuisines=list(getattr(p, "preferred_cuisines", None) or []),
        session_restrictions=restrictions,
        household_preferences=dict(getattr(p, "household_preferences", None) or {}),
    )

    history_rows = db.scalars(
        select(FoodPassportSnapshot)
        .where(FoodPassportSnapshot.user_id == user.id)
        .order_by(FoodPassportSnapshot.version.desc(), FoodPassportSnapshot.id.desc())
        .limit(8)
    ).all()

    return {
        "ok": True,
        "schema_version": PASSPORT_SCHEMA_VERSION,
        "passport_version": int(getattr(p, "passport_version", 1) or 1),
        "profile_version": int(p.version),
        "layers": {
            "hard_safety_restrictions": {
                "label": "Hard Safety Restrictions (Immutable to AI tools)",
                "permanent_diet": p.diet,
                "declared_allergens": sorted(set(p.allergens or [])),
                "tracked_catalogue_allergens": list(CANONICAL_ALLERGENS),
            },
            "explicit_session_constraints": {
                "label": "Active Session Constraints (DB-persisted across Genie & MCP)",
                "diet_override": restrictions.get("diet_override"),
                "extra_allergens": list(restrictions.get("extra_allergens") or []),
                "max_budget": restrictions.get("max_budget"),
                "max_eta_minutes": restrictions.get("max_eta_minutes"),
                "approved_budget_override": restrictions.get("approved_budget_override"),
            },
            "learned_soft_preferences": {
                "label": "Learned Soft Preferences (User-controllable)",
                "personalization_consent": bool(getattr(p, "personalization_enabled", True)),
                "preferred_cuisines": list(getattr(p, "preferred_cuisines", None) or []),
                "preferred_spice_level": getattr(p, "preferred_spice_level", None),
                "typical_budget_inr": int(p.default_budget),
                "default_delivery_notes": str(getattr(p, "delivery_notes", "") or ""),
                "household_preferences": dict(getattr(p, "household_preferences", None) or {}),
                "derived_from_orders": {
                    "has_history": learned.get("has_history", False),
                    "favourite_cuisines": learned.get("favourite_cuisines", []),
                    "preferred_spice_level": learned.get("preferred_spice_level"),
                    "typical_budget": learned.get("typical_budget"),
                },
            },
            "contextual_recommendations": {
                "label": "Contextual Suggestions (Soft IST meal period)",
                **contextual,
            },
        },
        "conflicts": conflicts,
        "snapshots": [
            {
                "version": row.version,
                "source": row.source,
                "created_at": row.created_at.isoformat(),
                "diet": (row.snapshot_json.get("hard_safety_restrictions") or {}).get("permanent_diet"),
                "allergens": (row.snapshot_json.get("hard_safety_restrictions") or {}).get("declared_allergens", []),
            }
            for row in history_rows
        ],
    }


def update_food_passport_service(
    db: Session,
    user: User,
    *,
    preferred_cuisines: list[str] | None = None,
    preferred_spice_level: int | None = None,
    clear_spice_level: bool = False,
    typical_budget_inr: int | None = None,
    delivery_notes: str | None = None,
    personalization_consent: bool | None = None,
    household_preferences: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Explicit user-controlled update of Food Passport soft preferences with versioned snapshot."""
    p = user.profile
    preview_invalidate = False

    if preferred_cuisines is not None:
        cleaned_c = [c.strip()[:48] for c in preferred_cuisines if isinstance(c, str) and c.strip()]
        p.preferred_cuisines = list(dict.fromkeys(cleaned_c))[:8]
    if clear_spice_level:
        p.preferred_spice_level = None
    elif preferred_spice_level is not None:
        p.preferred_spice_level = max(0, min(int(preferred_spice_level), 5))
    if typical_budget_inr is not None and int(typical_budget_inr) != p.default_budget:
        p.default_budget = max(50, min(int(typical_budget_inr), 100000))
        p.version += 1
        preview_invalidate = True
    if delivery_notes is not None:
        p.delivery_notes = delivery_notes.strip()[:240]
    if personalization_consent is not None:
        p.personalization_enabled = bool(personalization_consent)
    if household_preferences is not None:
        # Sanitize household preferences (only allow known safe fields, never addresses/secrets)
        hh_clean: dict[str, Any] = {}
        if isinstance(household_preferences.get("default_diners"), int):
            hh_clean["default_diners"] = max(1, min(household_preferences["default_diners"], 8))
        if isinstance(household_preferences.get("shared_diet"), str) and household_preferences["shared_diet"].strip():
            try:
                hh_clean["shared_diet"] = normalize_diet(household_preferences["shared_diet"])
            except ValueError as exc:
                return {"ok": False, "code": "INVALID_SCHEMA", "message": str(exc)}
        if isinstance(household_preferences.get("notes"), str):
            hh_clean["notes"] = household_preferences["notes"].strip()[:160]
        p.household_preferences = hh_clean

    p.passport_version = int(getattr(p, "passport_version", 1) or 1) + 1
    p.updated_at = utcnow()
    _record_snapshot(db, user.id, p, "explicit_update")
    invalidated = invalidate_pending_confirmations(db, user.id) if preview_invalidate else 0
    db.commit()

    out = get_food_passport_service(db, user)
    out["invalidated_previews"] = invalidated
    return out


def export_food_passport_service(user: User) -> dict[str, Any]:
    """Export safe, PII-free, credential-free Food Passport JSON."""
    payload = _portable_snapshot_payload(user.profile)
    payload["exported_at"] = utcnow().isoformat()
    return payload


def import_food_passport_service(
    db: Session,
    user: User,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Validate and safely import a Food Passport JSON.

    CRITICAL SAFETY INVARIANT:
    - NEVER silently removes existing declared allergens.
    - NEVER silently weakens permanent diet (takes stricter intersection).
    - Rejects malformed schemas or unsupported allergens/diets cleanly.
    - Invalidates pending order previews whenever safety or budget changes.
    """
    if not isinstance(payload, dict):
        return {"ok": False, "code": "INVALID_SCHEMA", "message": "Food Passport payload must be a JSON object."}

    try:
        serialized_size = len(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    except (TypeError, ValueError):
        return {"ok": False, "code": "INVALID_SCHEMA", "message": "Food Passport payload is not valid JSON."}
    if serialized_size > 16384:
        return {
            "ok": False,
            "code": "PAYLOAD_TOO_LARGE",
            "message": "Food Passport import exceeds the 16 KB safety limit.",
        }

    if payload.get("schema_version") != PASSPORT_SCHEMA_VERSION:
        return {
            "ok": False,
            "code": "UNSUPPORTED_SCHEMA",
            "message": f"Expected schema_version '{PASSPORT_SCHEMA_VERSION}'.",
        }

    # Recursively reject any payload attempting to smuggle credentials, tokens, or PII anywhere in tree
    forbidden_keys = {"token", "password", "password_hash", "jwt", "api_key", "secret", "address", "lat", "lng", "email"}
    leaked_set: set[str] = set()

    def _scan_keys(obj: Any, depth: int = 0) -> None:
        if depth > 8:
            return
        if isinstance(obj, dict):
            for k, v in obj.items():
                if isinstance(k, str) and k.lower() in forbidden_keys:
                    leaked_set.add(k.lower())
                _scan_keys(v, depth + 1)
        elif isinstance(obj, list):
            for item in obj[:50]:
                _scan_keys(item, depth + 1)

    _scan_keys(payload)
    leaked = sorted(leaked_set)
    if leaked:
        return {
            "ok": False,
            "code": "DISALLOWED_FIELDS",
            "message": f"Food Passport import must not include sensitive fields: {', '.join(leaked)}.",
        }

    hard = payload.get("hard_safety_restrictions")
    soft = payload.get("soft_preferences") or {}
    if not isinstance(hard, dict) or not isinstance(soft, dict):
        return {
            "ok": False,
            "code": "INVALID_SCHEMA",
            "message": "Food Passport must include 'hard_safety_restrictions' and 'soft_preferences' objects.",
        }

    try:
        imported_diet = normalize_diet(str(hard.get("permanent_diet") or user.profile.diet))
        imported_allergens = normalize_allergens(hard.get("declared_allergens") or [])
    except ValueError as exc:
        return {"ok": False, "code": "INVALID_SCHEMA", "message": str(exc)}

    p = user.profile
    existing_allergens = set(p.allergens or [])
    imported_allergen_set = set(imported_allergens)
    preserved_existing = sorted(existing_allergens - imported_allergen_set)
    merged_allergens = sorted(existing_allergens | imported_allergen_set)

    # Intersect diets so import can ONLY tighten permanent diet, never silently weaken it
    cur_veg, cur_jain = diet_to_rules(p.diet)
    imp_veg, imp_jain = diet_to_rules(imported_diet)
    merged_veg = (cur_veg & imp_veg) or {"veg"}
    merged_jain = cur_jain or imp_jain
    merged_diet = rules_to_diet_label(merged_veg, merged_jain)

    safety_protections_preserved: list[str] = []
    if preserved_existing:
        safety_protections_preserved.append(
            f"Retained your existing allergy protection(s): {', '.join(preserved_existing)} "
            "(import never silently removes declared allergies)."
        )
    if _DIET_STRICTNESS.get(imported_diet, 0) < _DIET_STRICTNESS.get(p.diet, 0):
        safety_protections_preserved.append(
            f"Kept your stricter permanent '{p.diet}' diet instead of weakening to '{imported_diet}'."
        )

    safety_changed = (merged_diet != p.diet) or (set(merged_allergens) != existing_allergens)
    p.diet = merged_diet
    p.allergens = merged_allergens

    if isinstance(soft.get("preferred_cuisines"), list):
        p.preferred_cuisines = list(
            dict.fromkeys(str(c).strip()[:48] for c in soft["preferred_cuisines"] if isinstance(c, str) and c.strip())
        )[:8]
    if soft.get("preferred_spice_level") is not None:
        try:
            sp = int(soft["preferred_spice_level"])
            if 0 <= sp <= 5:
                p.preferred_spice_level = sp
        except (TypeError, ValueError):
            pass
    if isinstance(soft.get("typical_budget_inr"), int) and 50 <= soft["typical_budget_inr"] <= 100000:
        if soft["typical_budget_inr"] != p.default_budget:
            p.default_budget = soft["typical_budget_inr"]
            safety_changed = True
    if isinstance(soft.get("default_delivery_notes"), str):
        p.delivery_notes = soft["default_delivery_notes"].strip()[:240]
    if isinstance(soft.get("personalization_consent"), bool):
        p.personalization_enabled = soft["personalization_consent"]
    if isinstance(soft.get("household_preferences"), dict):
        hh = soft["household_preferences"]
        hh_clean: dict[str, Any] = {}
        if isinstance(hh.get("default_diners"), int):
            hh_clean["default_diners"] = max(1, min(hh["default_diners"], 8))
        if isinstance(hh.get("shared_diet"), str) and hh["shared_diet"].strip():
            try:
                hh_clean["shared_diet"] = normalize_diet(hh["shared_diet"])
            except ValueError:
                pass
        if isinstance(hh.get("notes"), str):
            hh_clean["notes"] = hh["notes"].strip()[:160]
        p.household_preferences = hh_clean

    # City is optional on import; validate if supplied
    imp_city = payload.get("city")
    if isinstance(imp_city, str) and imp_city in SUPPORTED_CITIES and imp_city != p.city:
        p.city = imp_city
        safety_changed = True

    if safety_changed:
        p.version += 1
    p.passport_version = int(getattr(p, "passport_version", 1) or 1) + 1
    p.updated_at = utcnow()
    _record_snapshot(db, user.id, p, "json_import")
    invalidated = invalidate_pending_confirmations(db, user.id) if safety_changed else 0
    db.commit()

    out = get_food_passport_service(db, user)
    out["imported"] = True
    out["invalidated_previews"] = invalidated
    out["safety_protections_preserved"] = safety_protections_preserved
    return out
