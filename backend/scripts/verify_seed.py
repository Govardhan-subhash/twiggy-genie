"""Verify database seed integrity (counts, original IDs, no orphans or duplicates).

Usage:
    python scripts/verify_seed.py
"""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import func
from app.core.database import SessionLocal
from app.models.restaurant import Dish, Restaurant


def main() -> None:
    db = SessionLocal()
    try:
        rest_count = db.query(func.count(Restaurant.id)).scalar()
        dish_count = db.query(func.count(Dish.id)).scalar()
        r001 = db.get(Restaurant, "R001")
        d0001 = db.get(Dish, "D0001")

        valid_rest_ids = {r[0] for r in db.query(Restaurant.id).all()}
        orphan_dishes = db.query(Dish).filter(~Dish.restaurant_id.in_(valid_rest_ids)).count()
        closed_count = db.query(Restaurant).filter(Restaurant.is_open.is_(False)).count()

        print(f"Restaurants in DB: {rest_count} (expected 120)")
        print(f"Dishes in DB:      {dish_count} (expected 3000)")
        print(f"Closed restaurants:{closed_count}")
        print(f"Orphan dishes:     {orphan_dishes} (expected 0)")
        print(f"Sample R001:       {r001.name if r001 else 'MISSING'}")
        print(f"Sample D0001:      {d0001.name if d0001 else 'MISSING'}")

        assert rest_count == 120, f"Expected 120 restaurants, found {rest_count}"
        assert dish_count == 3000, f"Expected 3000 dishes, found {dish_count}"
        assert orphan_dishes == 0, f"Found {orphan_dishes} orphan dishes"
        assert r001 is not None and d0001 is not None, "Expected sample IDs R001 and D0001 missing"
        print("SEED VERIFICATION PASSED.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
