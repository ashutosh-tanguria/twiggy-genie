from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from backend.app.config import ALLERGEN_ALIASES, CANONICAL_ALLERGENS, SUPPORTED_CITIES, SUPPORTED_DIETS


def normalize_city(value: str) -> str:
    cleaned = value.strip()
    for city in SUPPORTED_CITIES:
        if city.lower() == cleaned.lower():
            return city
    # Handle common city aliases gracefully while validating against supported set
    aliases = {"bangalore": "Bengaluru", "bombay": "Mumbai", "madras": "Chennai", "new delhi": "Delhi"}
    if cleaned.lower() in aliases:
        return aliases[cleaned.lower()]
    raise ValueError(f"Unsupported city '{value}'. Supported cities: {', '.join(SUPPORTED_CITIES)}")


def normalize_diet(value: str) -> str:
    cleaned = value.strip().lower().replace("-", "").replace("_", "").replace(" ", "")
    mapping = {
        "veg": "veg",
        "vegetarian": "veg",
        "jain": "jain",
        "eggetarian": "eggetarian",
        "egg": "eggetarian",
        "nonveg": "nonveg",
        "nonvegetarian": "nonveg",
    }
    if cleaned not in mapping:
        raise ValueError(f"Unsupported diet '{value}'. Supported diets: {', '.join(SUPPORTED_DIETS)}")
    return mapping[cleaned]


def normalize_allergens(values: list[str] | None) -> list[str]:
    if not values:
        return []
    result: set[str] = set()
    unknown: list[str] = []
    for raw in values:
        key = raw.strip().lower().replace("-", "_")
        if not key:
            continue
        if key in ALLERGEN_ALIASES:
            result.add(ALLERGEN_ALIASES[key])
        elif key.replace("_", " ") in ALLERGEN_ALIASES:
            result.add(ALLERGEN_ALIASES[key.replace("_", " ")])
        else:
            unknown.append(raw)
    if unknown:
        raise ValueError(
            f"Unsupported allergen(s): {', '.join(unknown)}. Supported allergens: {', '.join(CANONICAL_ALLERGENS)}"
        )
    return sorted(result)


class SignupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    city: str = "Bengaluru"
    address: str = Field(default="City Centre", min_length=2, max_length=300)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    default_budget: int = Field(default=500, ge=50, le=100000)

    @field_validator("city")
    @classmethod
    def _v_city(cls, v: str) -> str:
        return normalize_city(v)

    @field_validator("diet")
    @classmethod
    def _v_diet(cls, v: str) -> str:
        return normalize_diet(v)

    @field_validator("allergens")
    @classmethod
    def _v_allergens(cls, v: list[str]) -> list[str]:
        return normalize_allergens(v)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class EvalTokenRequest(BaseModel):
    diet: str
    allergens: list[str] = Field(default_factory=list)
    city: str
    budget: int = Field(default=500, gt=0, le=100000)

    @field_validator("city")
    @classmethod
    def _v_city(cls, v: str) -> str:
        return normalize_city(v)

    @field_validator("diet")
    @classmethod
    def _v_diet(cls, v: str) -> str:
        return normalize_diet(v)

    @field_validator("allergens")
    @classmethod
    def _v_allergens(cls, v: list[str]) -> list[str]:
        return normalize_allergens(v)


class EvalTokenResponse(BaseModel):
    token: str


class ProfileResponse(BaseModel):
    user_id: str
    email: str
    name: str
    city: str
    address: str
    lat: float
    lng: float
    diet: str
    allergens: list[str]
    default_budget: int
    version: int
    personalization_enabled: bool = True
    is_evaluator: bool = False


class AuthResponse(BaseModel):
    token: str
    token_type: str = "bearer"
    expires_in: int
    profile: ProfileResponse


class ProfileUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    city: str | None = None
    address: str | None = Field(default=None, min_length=2, max_length=300)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    diet: str | None = None
    allergens: list[str] | None = None
    default_budget: int | None = Field(default=None, ge=50, le=100000)
    personalization_enabled: bool | None = None

    @field_validator("city")
    @classmethod
    def _v_city(cls, v: str | None) -> str | None:
        return normalize_city(v) if v is not None else None

    @field_validator("diet")
    @classmethod
    def _v_diet(cls, v: str | None) -> str | None:
        return normalize_diet(v) if v is not None else None

    @field_validator("allergens")
    @classmethod
    def _v_allergens(cls, v: list[str] | None) -> list[str] | None:
        return normalize_allergens(v) if v is not None else None


class PolicyError(BaseModel):
    ok: Literal[False] = False
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)
    retryable: bool = False


class AddToCartRequest(BaseModel):
    dish_id: str = Field(min_length=1, max_length=32)
    quantity: int = Field(default=1)


class UpdateCartItemRequest(BaseModel):
    dish_id: str = Field(min_length=1, max_length=32)
    quantity: int


class RemoveFromCartRequest(BaseModel):
    dish_id: str = Field(min_length=1, max_length=32)


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(min_length=1, max_length=128)
    acknowledge_high_value: bool = False


class ApproveOrderRequest(BaseModel):
    confirmation_id: str = Field(min_length=1, max_length=128)
    conversation_id: str | None = None
    confirm_high_value_step: bool = False


class SetOrderBudgetRequest(BaseModel):
    max_budget: int = Field(ge=50, le=100000)


class SetOrderEtaRequest(BaseModel):
    max_eta_minutes: int | None = Field(default=None, ge=5, le=180)


class ApplyMealPlanItem(BaseModel):
    dish_id: str = Field(min_length=1, max_length=32)
    quantity: int = Field(default=1, ge=1, le=50)


class ApplyMealPlanRequest(BaseModel):
    items: list[ApplyMealPlanItem] = Field(min_length=1, max_length=20)
    replace_existing: bool = True


class MealPlanDinerInput(BaseModel):
    label: str = Field(default="Diner", min_length=1, max_length=60)
    diet: str | None = None
    allergens: list[str] = Field(default_factory=list)


class MealPlanRequest(BaseModel):
    mode: str = "complete_meal"
    budget: int | None = Field(default=None, ge=50, le=100000)
    diners_count: int = Field(default=1, ge=1, le=8)
    diners: list[MealPlanDinerInput] | None = None
    cuisine: str | None = None
    max_eta_minutes: int | None = Field(default=None, ge=5, le=180)
    include_starter: bool = False
    include_dessert: bool = False
    shared_dishes: bool = False


class WhatIfRequest(BaseModel):
    query: str | None = None
    cuisine: str | None = None
    diet: str | None = None
    exclude_allergens: list[str] = Field(default_factory=list)
    max_price: int | None = None
    max_total: int | None = None
    max_eta_minutes: int | None = None
    min_spice_level: int | None = None
    max_spice_level: int | None = None
    quantity: int = Field(default=1, ge=1, le=50)


class TogglePersonalizationRequest(BaseModel):
    enabled: bool


class CreateGroupRequest(BaseModel):
    title: str = Field(default="Group Dining", min_length=1, max_length=120)
    budget_cap: int = Field(default=2000, ge=100, le=100000)
    restaurant_id: str | None = None


class AddGroupItemRequest(BaseModel):
    dish_id: str = Field(min_length=1, max_length=32)
    quantity: int = Field(default=1, ge=1, le=50)
    is_shared: bool = False


class ApproveGroupOrderRequest(BaseModel):
    confirmation_id: str = Field(min_length=1, max_length=128)
    confirm_high_value_step: bool = False


class RevokeMcpTokenRequest(BaseModel):
    token: str | None = Field(default=None, min_length=10, max_length=2048)
    jti: str | None = Field(default=None, min_length=8, max_length=96)


class MintMcpTokenRequest(BaseModel):
    label: str = Field(default="Personal MCP Client", min_length=1, max_length=80)
    ttl_minutes: int = Field(default=1440, ge=15, le=10080)
    scopes: list[str] | None = None

    @field_validator("scopes")
    @classmethod
    def _v_scopes(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        allowed = {
            "catalogue:read",
            "cart:read",
            "cart:write",
            "orders:preview",
            "orders:place",
            "orders:track",
            "orders:cancel",
        }
        if len(v) == 0:
            raise ValueError(f"At least one valid MCP scope is required. Allowed: {', '.join(sorted(allowed))}")
        cleaned: list[str] = []
        invalid: list[str] = []
        for raw in v:
            s = raw.strip()
            if s in allowed:
                cleaned.append(s)
            else:
                invalid.append(raw)
        if invalid:
            raise ValueError(
                f"Invalid MCP scope(s): {', '.join(invalid)}. Allowed: {', '.join(sorted(allowed))}"
            )
        return list(dict.fromkeys(cleaned))


class FoodPassportUpdateRequest(BaseModel):
    preferred_cuisines: list[str] | None = None
    preferred_spice_level: int | None = Field(default=None, ge=0, le=5)
    clear_spice_level: bool = False
    typical_budget_inr: int | None = Field(default=None, ge=50, le=100000)
    delivery_notes: str | None = Field(default=None, max_length=240)
    personalization_consent: bool | None = None
    household_preferences: dict[str, Any] | None = None


class FoodPassportImportRequest(BaseModel):
    passport: dict[str, Any]


class CreateAutopilotPlanRequest(BaseModel):
    prompt_text: str | None = Field(default=None, max_length=300)
    title: str | None = Field(default=None, max_length=140)
    schedule_type: str | None = Field(default=None, max_length=32)
    schedule_days: list[str] | None = None
    meal_slot: str | None = Field(default=None, max_length=24)
    budget_cap: int | None = Field(default=None, ge=50, le=100000)
    cuisine: str | None = Field(default=None, max_length=64)
    diners_count: int | None = Field(default=None, ge=1, le=8)
    reminder_opt_in: bool = False


class ReconcileRequest(BaseModel):
    conversation_id: str | None = None
    trigger: str = Field(default="client_reconnect", max_length=48)


class UpdateGroupBudgetRequest(BaseModel):
    budget_cap: int = Field(ge=100, le=100000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    conversation_id: str | None = None
    stream: bool = True
    recommendation_mode: str | None = None


class OrderTimelineStep(BaseModel):
    status: str
    label: str
    reached: bool
    timestamp: datetime | None = None
