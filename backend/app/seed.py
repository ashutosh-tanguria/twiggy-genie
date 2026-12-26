from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.cache import invalidate_catalogue_caches
from backend.app.config import CANONICAL_ALLERGENS, DATA_DIR, SUPPORTED_CITIES
from backend.app.models import Dish, Restaurant


def seed_catalogue(db: Session, data_dir: Path = DATA_DIR) -> dict[str, int]:
    """Idempotently seed all 120 restaurants and 3,000 dishes preserving exact original IDs."""
    restaurants_path = data_dir / "restaurants.json"
    dishes_path = data_dir / "dishes.json"

    with restaurants_path.open("r", encoding="utf-8") as f:
        restaurants_raw: list[dict] = json.load(f)
    with dishes_path.open("r", encoding="utf-8") as f:
        dishes_raw: list[dict] = json.load(f)

    # Validate original dataset invariants before writing
    seen_r_ids: set[str] = set()
    for r in restaurants_raw:
        rid = r["id"]
        if rid in seen_r_ids:
            raise ValueError(f"Duplicate restaurant ID: {rid}")
        if r["city"] not in SUPPORTED_CITIES:
            raise ValueError(f"Unexpected city in dataset: {r['city']}")
        seen_r_ids.add(rid)

    seen_d_ids: set[str] = set()
    for d in dishes_raw:
        did = d["id"]
        if did in seen_d_ids:
            raise ValueError(f"Duplicate dish ID: {did}")
        if d["restaurant_id"] not in seen_r_ids:
            raise ValueError(f"Dish {did} references unknown restaurant {d['restaurant_id']}")
        if d["veg_type"] not in {"veg", "egg", "nonveg"}:
            raise ValueError(f"Invalid veg_type for {did}: {d['veg_type']}")
        if d["price"] <= 0 or d["prep_minutes"] <= 0:
            raise ValueError(f"Invalid price/prep for {did}")
        for a in d["allergens"]:
            if a not in CANONICAL_ALLERGENS:
                raise ValueError(f"Unknown allergen '{a}' in dish {did}")
        seen_d_ids.add(did)

    existing_r = {row.id: row for row in db.scalars(select(Restaurant)).all()}
    r_inserted = 0
    for r in restaurants_raw:
        obj = existing_r.get(r["id"])
        if obj is None:
            db.add(
                Restaurant(
                    id=r["id"],
                    name=r["name"],
                    city=r["city"],
                    cuisine=r["cuisine"],
                    description=r.get("description", ""),
                    lat=float(r["lat"]),
                    lng=float(r["lng"]),
                    rating=float(r["rating"]),
                    open_hours=str(r["open_hours"]),
                    is_open=bool(r["is_open"]),
                    price_band=int(r["price_band"]),
                )
            )
            r_inserted += 1
        else:
            obj.name = r["name"]
            obj.city = r["city"]
            obj.cuisine = r["cuisine"]
            obj.description = r.get("description", "")
            obj.lat = float(r["lat"])
            obj.lng = float(r["lng"])
            obj.rating = float(r["rating"])
            obj.open_hours = str(r["open_hours"])
            obj.is_open = bool(r["is_open"])
            obj.price_band = int(r["price_band"])

    db.flush()

    existing_d = {row.id: row for row in db.scalars(select(Dish)).all()}
    d_inserted = 0
    for d in dishes_raw:
        obj = existing_d.get(d["id"])
        allergens = sorted(set(d.get("allergens", [])))
        if obj is None:
            db.add(
                Dish(
                    id=d["id"],
                    restaurant_id=d["restaurant_id"],
                    name=d["name"],
                    veg_type=d["veg_type"],
                    jain_friendly=bool(d["jain_friendly"]),
                    spice_level=int(d["spice_level"]),
                    allergens=allergens,
                    price=int(d["price"]),
                    prep_minutes=int(d["prep_minutes"]),
                    rating=float(d["rating"]),
                )
            )
            d_inserted += 1
        else:
            obj.restaurant_id = d["restaurant_id"]
            obj.name = d["name"]
            obj.veg_type = d["veg_type"]
            obj.jain_friendly = bool(d["jain_friendly"])
            obj.spice_level = int(d["spice_level"])
            obj.allergens = allergens
            obj.price = int(d["price"])
            obj.prep_minutes = int(d["prep_minutes"])
            obj.rating = float(d["rating"])

    db.commit()
    invalidate_catalogue_caches()

    total_r = db.scalar(select(func.count(Restaurant.id))) or 0
    total_d = db.scalar(select(func.count(Dish.id))) or 0
    return {
        "restaurants_total": int(total_r),
        "dishes_total": int(total_d),
        "restaurants_inserted": r_inserted,
        "dishes_inserted": d_inserted,
    }
