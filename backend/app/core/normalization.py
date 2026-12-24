"""Normalization helpers for diet preferences, allergens, and cities.

Dataset files use singular allergen names (e.g. 'peanut', 'tree_nut', 'egg'),
while users and external API callers may write plurals or mixed case
(e.g. 'peanuts', 'Tree Nuts', 'eggs'). Normalizing in one shared module
prevents silent safety bypasses from spelling differences.
"""

from __future__ import annotations

ALLOWED_DIETS = {"veg", "jain", "eggetarian", "nonveg"}

DIET_ALIASES = {
    "veg": "veg",
    "vegetarian": "veg",
    "pure veg": "veg",
    "jain": "jain",
    "jain-friendly": "jain",
    "eggetarian": "eggetarian",
    "egg": "eggetarian",
    "nonveg": "nonveg",
    "non-veg": "nonveg",
    "non veg": "nonveg",
    "non-vegetarian": "nonveg",
    "non vegetarian": "nonveg",
}

ALLERGEN_ALIASES = {
    "peanut": "peanut",
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "tree_nut": "tree_nut",
    "tree_nuts": "tree_nut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "treenut": "tree_nut",
    "nuts": "tree_nut",
    "dairy": "dairy",
    "milk": "dairy",
    "lactose": "dairy",
    "gluten": "gluten",
    "wheat": "gluten",
    "soy": "soy",
    "soya": "soy",
    "soybean": "soy",
    "egg": "egg",
    "eggs": "egg",
    "shellfish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "fish": "fish",
    "sesame": "sesame",
}

CITY_ALIASES = {
    "bangalore": "Bengaluru",
    "bengaluru": "Bengaluru",
    "bombay": "Mumbai",
    "mumbai": "Mumbai",
    "new delhi": "Delhi",
    "delhi": "Delhi",
    "hyderabad": "Hyderabad",
    "chennai": "Chennai",
    "madras": "Chennai",
    "pune": "Pune",
}


def normalize_diet(diet: str | None) -> str | None:
    """Normalize a diet string to one of: veg, jain, eggetarian, nonveg."""
    if diet is None:
        return None
    cleaned = diet.strip().lower()
    if not cleaned:
        return None
    if cleaned in DIET_ALIASES:
        return DIET_ALIASES[cleaned]
    raise ValueError(
        f"Unsupported diet '{diet}'. Allowed values: veg, jain, eggetarian, nonveg."
    )


def normalize_allergen(allergen: str) -> str:
    """Normalize one allergen string to the dataset's canonical singular form."""
    cleaned = allergen.strip().lower()
    if cleaned in ALLERGEN_ALIASES:
        return ALLERGEN_ALIASES[cleaned]
    return cleaned.replace(" ", "_").rstrip("s") if cleaned.endswith("s") and cleaned not in {"sesame"} else cleaned.replace(" ", "_")


def normalize_allergens(allergens: list[str] | None) -> list[str]:
    """Return a deduplicated, sorted list of canonical allergen names."""
    if not allergens:
        return []
    result = {normalize_allergen(a) for a in allergens if a and a.strip()}
    return sorted(result)


def normalize_city(city: str | None) -> str | None:
    """Normalize common city aliases (e.g., Bangalore -> Bengaluru)."""
    if city is None:
        return None
    cleaned = city.strip()
    if not cleaned:
        return None
    return CITY_ALIASES.get(cleaned.lower(), cleaned)
