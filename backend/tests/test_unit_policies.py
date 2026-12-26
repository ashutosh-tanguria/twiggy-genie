from __future__ import annotations

from datetime import UTC, datetime

import pytest

from backend.app.policies import (
    classify_yes_gate_message,
    compute_travel_minutes,
    diet_to_rules,
    extract_user_constraints,
    haversine_km,
    is_within_open_hours,
    normalize_allergen_token,
)


def test_diet_rule_sets():
    assert diet_to_rules("veg") == ({"veg"}, False)
    assert diet_to_rules("jain") == ({"veg"}, True)
    assert diet_to_rules("eggetarian") == ({"veg", "egg"}, False)
    assert diet_to_rules("nonveg") == ({"veg", "egg", "nonveg"}, False)
    with pytest.raises(ValueError):
        diet_to_rules("paleo")


def test_allergen_aliases():
    assert normalize_allergen_token("moongfali") == "peanut"
    assert normalize_allergen_token("groundnut") == "peanut"
    assert normalize_allergen_token("kaju") == "tree_nut"
    assert normalize_allergen_token("badam") == "tree_nut"
    assert normalize_allergen_token("doodh") == "dairy"
    assert normalize_allergen_token("prawns") == "shellfish"
    assert normalize_allergen_token("anda") == "egg"
    assert normalize_allergen_token("soya") == "soy"
    assert normalize_allergen_token("wheat") == "gluten"
    assert normalize_allergen_token("sesame") is None


def test_haversine_and_travel_eta():
    dist = haversine_km(12.96801, 77.58710, 13.04221, 77.61355)
    assert 8.0 < dist < 9.5
    d_km, mins = compute_travel_minutes(12.96801, 77.58710, 13.04221, 77.61355)
    assert d_km == round(dist, 2)
    assert mins >= 25


def test_open_hours_including_overnight_ist():
    # 14:30 UTC == 20:00 IST (open for both 10:00-23:00 and 18:00-02:00)
    t_evening = datetime(2026, 12, 26, 14, 30, tzinfo=UTC)
    assert is_within_open_hours("10:00-23:00", t_evening) is True
    assert is_within_open_hours("18:00-02:00", t_evening) is True

    # 19:30 UTC == 01:00 IST (closed for 10:00-23:00, open for overnight 18:00-02:00)
    t_late = datetime(2026, 12, 26, 19, 30, tzinfo=UTC)
    assert is_within_open_hours("10:00-23:00", t_late) is False
    assert is_within_open_hours("18:00-02:00", t_late) is True

    # 21:00 UTC == 02:30 IST (closed for both)
    t_closed = datetime(2026, 12, 26, 21, 0, tzinfo=UTC)
    assert is_within_open_hours("18:00-02:00", t_closed) is False


def test_chat_constraint_extraction_english_and_hinglish():
    c1 = extract_user_constraints(
        "Bhai kuch spicy vegetarian food mangwa do under ₹300, moongfali nahi chahiye aur 30 minutes ke andar aa jaye"
    )
    assert "peanut" in c1.allergens
    assert c1.diet == "veg"
    assert c1.max_budget == 300
    assert c1.max_eta_minutes == 30

    c2 = extract_user_constraints("jain food, gluten free, no kaju")
    assert c2.diet == "jain"
    assert sorted(c2.allergens) == ["gluten", "tree_nut"]

    c3 = extract_user_constraints("I am allergic to sesame")
    assert "sesame" in c3.unknown_allergens


def test_yes_gate_strict_classifier():
    # Valid unambiguous approvals
    for phrase in ("yes", "Yes!", "confirm order", "haan", "haan kar do", "order kar do", "go ahead"):
        assert classify_yes_gate_message(phrase) == "APPROVE", phrase

    # Explicit rejections
    for phrase in ("no", "cancel", "don't order", "nahi", "mat karo"):
        assert classify_yes_gate_message(phrase) == "REJECT", phrase

    # Ambiguous, conditional, quoted, or edit messages MUST NOT approve (A20)
    for phrase in (
        "Yes, but make it two",
        "yes, show me the price",
        "don't order yet",
        '"yes"',
        "yes?",
        "yes add one more",
        "yes change to dosa",
        "not yes",
        "maybe yes",
        "order 2 biryanis",
    ):
        assert classify_yes_gate_message(phrase) != "APPROVE", phrase
