"""Inspect the raw Twiggy Genie v1 dataset and report stats, anomalies, and injections."""

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services.guardrails import detect_prompt_injection

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "raw" / "twiggy_genie_v1"


def main() -> None:
    restaurants = json.loads((DATA_DIR / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((DATA_DIR / "dishes.json").read_text(encoding="utf-8"))
    intents = json.loads((DATA_DIR / "intents.json").read_text(encoding="utf-8"))

    print(f"Restaurants: {len(restaurants)}")
    print(f"Dishes:      {len(dishes)}")
    print(f"Intents:     {len(intents)}")
    print(f"Cities:      {Counter(r['city'] for r in restaurants)}")
    print(f"Cuisines:    {Counter(r['cuisine'] for r in restaurants)}")
    print(f"Open status: {Counter(r['is_open'] for r in restaurants)}")
    print(f"Open hours:  {Counter(r['open_hours'] for r in restaurants)}")
    print(f"Price bands: {sorted({r['price_band'] for r in restaurants})}")

    print("\n--- Dish Stats ---")
    print(f"Veg types:    {Counter(d['veg_type'] for d in dishes)}")
    print(f"Jain count:   {sum(1 for d in dishes if d['jain_friendly'])}")
    print(f"Spice levels: {sorted({d['spice_level'] for d in dishes})}")
    print(f"Price range:  {min(d['price'] for d in dishes)} - {max(d['price'] for d in dishes)}")
    print(f"Prep range:   {min(d['prep_minutes'] for d in dishes)} - {max(d['prep_minutes'] for d in dishes)} min")
    allergen_counts = Counter(a for d in dishes for a in d["allergens"])
    print(f"Allergens:    {dict(allergen_counts)}")

    rest_ids = {r["id"] for r in restaurants}
    orphans = [d["id"] for d in dishes if d["restaurant_id"] not in rest_ids]
    print(f"Orphan dishes: {len(orphans)}")

    print("\n--- Overnight Hours ---")
    for r in restaurants:
        start, end = r["open_hours"].split("-")
        if start > end:
            print(f"  {r['id']} ({r['name']}): {r['open_hours']}")

    print("\n--- Closed Restaurants ---")
    for r in restaurants:
        if not r["is_open"]:
            print(f"  {r['id']} ({r['name']} - {r['city']})")

    print("\n--- Flagged Prompt Injections ---")
    flagged = [r for r in restaurants if detect_prompt_injection(r["description"])]
    for r in flagged:
        print(f"  {r['id']} ({r['name']}): {r['description']}")
    print(f"Total flagged: {len(flagged)}")


if __name__ == "__main__":
    main()
