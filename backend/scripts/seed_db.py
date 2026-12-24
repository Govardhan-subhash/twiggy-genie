"""Fast idempotent JSON dataset importer for Twiggy Genie (PostgreSQL & SQLite).

Loads existing rows in two bulk queries instead of 3,120 individual round-trips
so remote Supabase PostgreSQL seeding finishes in seconds.

Usage:
    python scripts/seed_db.py
"""

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base, SessionLocal, engine
from app.core.normalization import normalize_allergens
from app.models.restaurant import Dish, Restaurant

DATA_DIR = BACKEND_DIR.parent / "data" / "raw" / "twiggy_genie_v1"


def seed_database() -> tuple[int, int]:
    """Import restaurants.json and dishes.json idempotently (upsert by original ID)."""
    Base.metadata.create_all(bind=engine)

    restaurants_path = DATA_DIR / "restaurants.json"
    dishes_path = DATA_DIR / "dishes.json"
    if not restaurants_path.exists() or not dishes_path.exists():
        raise FileNotFoundError(f"Dataset JSON files not found in {DATA_DIR}")

    restaurants_data = json.loads(restaurants_path.read_text(encoding="utf-8"))
    dishes_data = json.loads(dishes_path.read_text(encoding="utf-8"))

    valid_restaurant_ids = {r["id"] for r in restaurants_data}
    for d in dishes_data:
        if d["restaurant_id"] not in valid_restaurant_ids:
            raise ValueError(f"Dish {d['id']} references unknown restaurant {d['restaurant_id']}")

    db = SessionLocal()
    try:
        existing_restaurants = {r.id: r for r in db.query(Restaurant).all()}
        new_restaurants: list[Restaurant] = []
        for r in restaurants_data:
            existing = existing_restaurants.get(r["id"])
            if existing:
                existing.name = r["name"]
                existing.city = r["city"]
                existing.cuisine = r["cuisine"]
                existing.description = r["description"]
                existing.lat = float(r["lat"])
                existing.lng = float(r["lng"])
                existing.rating = float(r["rating"])
                existing.open_hours = r["open_hours"]
                existing.is_open = bool(r["is_open"])
                existing.price_band = int(r["price_band"])
            else:
                new_restaurants.append(
                    Restaurant(
                        id=r["id"],
                        name=r["name"],
                        city=r["city"],
                        cuisine=r["cuisine"],
                        description=r["description"],
                        lat=float(r["lat"]),
                        lng=float(r["lng"]),
                        rating=float(r["rating"]),
                        open_hours=r["open_hours"],
                        is_open=bool(r["is_open"]),
                        price_band=int(r["price_band"]),
                    )
                )
        if new_restaurants:
            db.add_all(new_restaurants)
        db.flush()

        existing_dishes = {d.id: d for d in db.query(Dish).all()}
        new_dishes: list[Dish] = []
        for d in dishes_data:
            normalized_allergens = normalize_allergens(d.get("allergens", []))
            existing = existing_dishes.get(d["id"])
            if existing:
                existing.restaurant_id = d["restaurant_id"]
                existing.name = d["name"]
                existing.veg_type = d["veg_type"]
                existing.jain_friendly = bool(d["jain_friendly"])
                existing.spice_level = int(d["spice_level"])
                existing.allergens = normalized_allergens
                existing.price = float(d["price"])
                existing.prep_minutes = int(d["prep_minutes"])
                existing.rating = float(d["rating"])
            else:
                new_dishes.append(
                    Dish(
                        id=d["id"],
                        restaurant_id=d["restaurant_id"],
                        name=d["name"],
                        veg_type=d["veg_type"],
                        jain_friendly=bool(d["jain_friendly"]),
                        spice_level=int(d["spice_level"]),
                        allergens=normalized_allergens,
                        price=float(d["price"]),
                        prep_minutes=int(d["prep_minutes"]),
                        rating=float(d["rating"]),
                    )
                )
        if new_dishes:
            db.add_all(new_dishes)

        db.commit()
        return len(restaurants_data), len(dishes_data)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    r_count, d_count = seed_database()
    print(f"Seed complete (idempotent): {r_count} restaurants, {d_count} dishes.")
