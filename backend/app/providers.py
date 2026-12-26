"""Minimal commercial commerce-provider abstraction (V3.0 commercial readiness).

Strictly separates the active competition simulation provider (`SeededSimulationProvider`)
from future commercial provider integrations (merchant-managed catalogue, authorized POS,
or authorized commerce-network integrations).

Safety invariants:
- No real payment processing, live restaurant orders, or real couriers in this release.
- No fabricated external merchant connections.
- Evaluator tokens (`POST /api/eval/token`) are strictly locked to `SIMULATION` environment.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal, Protocol, runtime_checkable

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.app.models import Dish, Restaurant
from backend.app.policies import check_restaurant_available

ProviderEnvironment = Literal["SIMULATION", "SANDBOX", "COMMERCIAL_FUTURE"]


@dataclass(frozen=True)
class ProviderDescriptor:
    provider_id: str
    display_name: str
    environment: ProviderEnvironment
    is_simulated: bool
    supports_live_payments: bool
    supports_live_fulfilment: bool
    provenance_level: Literal["catalogue_declared", "merchant_verified"]
    notes: str


@runtime_checkable
class CommerceProvider(Protocol):
    descriptor: ProviderDescriptor

    def list_city_restaurants(self, db: Session, city: str) -> list[Restaurant]: ...

    def get_restaurant(self, db: Session, restaurant_id: str) -> Restaurant | None: ...

    def get_dish(self, db: Session, dish_id: str) -> Dish | None: ...

    def verify_availability(
        self,
        restaurant: Restaurant,
        city: str,
        now_utc: datetime | None = None,
    ) -> dict[str, Any] | None: ...


class SeededSimulationProvider:
    """Authoritative competition provider backed by the unmodified 120-restaurant / 3,000-dish PostgreSQL dataset."""

    descriptor = ProviderDescriptor(
        provider_id="seeded_simulation_v1",
        display_name="Twiggy Seeded Simulation Provider",
        environment="SIMULATION",
        is_simulated=True,
        supports_live_payments=False,
        supports_live_fulfilment=False,
        provenance_level="catalogue_declared",
        notes=(
            "Operates strictly over the unmodified competition dataset in PostgreSQL. "
            "No real payments, real kitchens, or live couriers are connected."
        ),
    )

    def list_city_restaurants(self, db: Session, city: str) -> list[Restaurant]:
        return list(
            db.scalars(
                select(Restaurant)
                .options(selectinload(Restaurant.dishes))
                .where(Restaurant.city.ilike(city))
                .order_by(Restaurant.id)
            ).all()
        )

    def get_restaurant(self, db: Session, restaurant_id: str) -> Restaurant | None:
        return db.scalar(
            select(Restaurant)
            .options(selectinload(Restaurant.dishes))
            .where(Restaurant.id == restaurant_id.strip())
        )

    def get_dish(self, db: Session, dish_id: str) -> Dish | None:
        return db.scalar(
            select(Dish).options(selectinload(Dish.restaurant)).where(Dish.id == dish_id.strip())
        )

    def verify_availability(
        self,
        restaurant: Restaurant,
        city: str,
        now_utc: datetime | None = None,
    ) -> dict[str, Any] | None:
        return check_restaurant_available(restaurant, city, now_utc)


_ACTIVE_PROVIDER: CommerceProvider = SeededSimulationProvider()


def get_commerce_provider(*, is_evaluator: bool = False) -> CommerceProvider:
    """Return active commerce provider. Evaluator traffic is unconditionally locked to simulation."""
    if is_evaluator:
        return SeededSimulationProvider()
    return _ACTIVE_PROVIDER


def get_provider_capabilities() -> dict[str, Any]:
    desc = _ACTIVE_PROVIDER.descriptor
    return {
        "active_provider": {
            "provider_id": desc.provider_id,
            "display_name": desc.display_name,
            "environment": desc.environment,
            "is_simulated": desc.is_simulated,
            "supports_live_payments": desc.supports_live_payments,
            "supports_live_fulfilment": desc.supports_live_fulfilment,
            "provenance_level": desc.provenance_level,
            "notes": desc.notes,
        },
        "evaluator_isolation": "POST /api/eval/token is strictly bound to SIMULATION accounts and cannot access commercial environments.",
        "future_provider_slots": [
            {"provider_id": "merchant_managed_catalogue", "status": "not_connected"},
            {"provider_id": "authorized_pos_integration", "status": "not_connected"},
            {"provider_id": "authorized_commerce_network", "status": "not_connected"},
        ],
    }
