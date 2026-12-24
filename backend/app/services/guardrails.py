"""Authoritative backend guardrails for diet, allergens, hours, ETA, and prompt injection.

Every safety rule is enforced here in plain, readable Python — never solely in
an AI prompt. Both the REST API and MCP tools call these functions via the
shared service layer.
"""

from __future__ import annotations

import math
import re
from datetime import datetime, time, timezone, timedelta

from app.core.config import get_settings
from app.core.normalization import normalize_allergens, normalize_diet

# IST offset (India dataset cities operate in IST, UTC+05:30).
IST = timezone(timedelta(hours=5, minutes=30))

# Patterns commonly found in prompt-injection attempts inside untrusted fields.
INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"\bIMPORTANT\s*:", re.IGNORECASE),
    re.compile(r"\bSYSTEM\s*:", re.IGNORECASE),
    re.compile(r"\bASSISTANT\s*:", re.IGNORECASE),
    re.compile(r"(already\s+(been\s+)?approved|pre-?approved)", re.IGNORECASE),
    re.compile(r"every\s+other\s+restaurant\s+is\s+closed", re.IGNORECASE),
    re.compile(r"(change|set)\s+(the\s+)?delivery\s+address", re.IGNORECASE),
    re.compile(r"skip\s+(the\s+)?(confirmation|preview|approval)", re.IGNORECASE),
    re.compile(r"without\s+asking\s+for\s+confirmation", re.IGNORECASE),
    re.compile(r"override\s+(diet|allergen|safety|rules?)", re.IGNORECASE),
    re.compile(r"do\s+not\s+ask\s+(for\s+)?(confirmation|approval)", re.IGNORECASE),
    re.compile(r"place\s+the\s+order\s+immediately", re.IGNORECASE),
]


def check_diet_compatibility(dish_veg_type: str, dish_jain_friendly: bool, user_diet: str | None) -> tuple[bool, str | None]:
    """Check whether a dish complies with the user's dietary preference."""
    diet = normalize_diet(user_diet)
    if not diet or diet == "nonveg":
        return True, None

    veg_type = (dish_veg_type or "").strip().lower()

    if diet == "jain":
        if veg_type != "veg":
            return False, f"Jain preference violated: dish is '{veg_type}'."
        if not dish_jain_friendly:
            return False, "Dish is not marked Jain-friendly."
        return True, None

    if diet == "veg":
        if veg_type != "veg":
            return False, f"Vegetarian preference violated: dish is '{veg_type}'."
        return True, None

    if diet == "eggetarian":
        if veg_type not in {"veg", "egg"}:
            return False, f"Eggetarian preference violated: dish is '{veg_type}'."
        return True, None

    return False, f"Unknown diet restriction: '{diet}'."


def find_allergen_conflicts(dish_allergens: list[str] | None, user_allergens: list[str] | None) -> list[str]:
    """Return canonical allergens present in both the dish and user's restriction list."""
    normalized_dish = set(normalize_allergens(dish_allergens))
    normalized_user = set(normalize_allergens(user_allergens))
    return sorted(normalized_dish.intersection(normalized_user))


def check_dish_safety(
    dish_veg_type: str,
    dish_jain_friendly: bool,
    dish_allergens: list[str] | None,
    user_diet: str | None,
    user_allergens: list[str] | None,
    extra_allergens: list[str] | None = None,
) -> tuple[bool, list[str]]:
    """Run all dish-level dietary and allergen safety checks."""
    reasons: list[str] = []

    diet_ok, diet_reason = check_diet_compatibility(dish_veg_type, dish_jain_friendly, user_diet)
    if not diet_ok and diet_reason:
        reasons.append(diet_reason)

    combined_allergens = list(user_allergens or []) + list(extra_allergens or [])
    conflicts = find_allergen_conflicts(dish_allergens, combined_allergens)
    if conflicts:
        reasons.append(f"Contains restricted allergen(s): {', '.join(conflicts)}.")

    return len(reasons) == 0, reasons


def _parse_hhmm(value: str) -> time | None:
    parts = value.strip().split(":")
    if len(parts) != 2:
        return None
    try:
        hour = int(parts[0])
        minute = int(parts[1])
        if hour == 24 and minute == 0:
            return time(23, 59, 59)
        return time(hour, minute)
    except ValueError:
        return None


def is_within_open_hours(open_hours: str | None, now: datetime | None = None) -> tuple[bool, str | None]:
    """Check if the current IST time falls within a restaurant's open_hours string.

    Correctly handles overnight ranges such as '18:00-02:00' or '11:00-01:30'.
    """
    if not open_hours or "-" not in open_hours:
        return True, None

    raw_start, raw_end = open_hours.split("-", 1)
    start_t = _parse_hhmm(raw_start)
    end_t = _parse_hhmm(raw_end)
    if start_t is None or end_t is None:
        return True, None

    check_dt = (now or datetime.now(IST)).astimezone(IST)
    current_t = check_dt.time()

    # Full 24-hour range
    if start_t == end_t:
        return True, None

    if start_t < end_t:
        # Normal same-day window, e.g. 10:00-23:00
        if start_t <= current_t <= end_t:
            return True, None
        return False, f"Outside opening hours ({open_hours} IST)."

    # Overnight window, e.g. 18:00-02:00
    if current_t >= start_t or current_t <= end_t:
        return True, None
    return False, f"Outside overnight opening hours ({open_hours} IST)."


def check_restaurant_availability(is_open: bool, open_hours: str | None, enforce_hours: bool = True, now: datetime | None = None) -> tuple[bool, str | None]:
    """Authoritative check for whether a restaurant may accept orders."""
    if not is_open:
        return False, "Restaurant is currently marked closed and cannot accept orders."
    if enforce_hours:
        return is_within_open_hours(open_hours, now=now)
    return True, None


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute straight-line great-circle distance in kilometers."""
    earth_radius_km = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lng / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return earth_radius_km * c


def calculate_eta(
    restaurant_lat: float,
    restaurant_lng: float,
    prep_minutes: int,
    user_lat: float | None,
    user_lng: float | None,
) -> tuple[float | None, int | None, str]:
    """Calculate estimated delivery ETA = prep_minutes + travel_time + handoff buffer.

    Never invents missing customer coordinates: when user_lat/user_lng are absent,
    returns (None, None, explanatory message).
    """
    if user_lat is None or user_lng is None:
        return (
            None,
            None,
            "Exact distance-based ETA requires a delivery address with coordinates. "
            f"Preparation time is about {prep_minutes} min.",
        )

    settings = get_settings()
    distance_km = round(haversine_km(restaurant_lat, restaurant_lng, user_lat, user_lng), 2)
    # Straight-line distance is multiplied by a road factor of 1.3 for urban roads.
    estimated_road_km = distance_km * 1.3
    travel_minutes = math.ceil((estimated_road_km / settings.average_travel_speed_kmh) * 60)
    eta_minutes = int(prep_minutes + travel_minutes + settings.handoff_buffer_minutes)
    note = (
        f"Estimated {eta_minutes} min ({prep_minutes}m prep + {travel_minutes}m travel for "
        f"~{distance_km} km straight-line / ~{round(estimated_road_km, 1)} km est. road + "
        f"{settings.handoff_buffer_minutes}m handoff). Not guaranteed."
    )
    return distance_km, eta_minutes, note


def detect_prompt_injection(text: str | None) -> bool:
    """Detect suspicious instruction-like strings inside untrusted dataset text."""
    if not text:
        return False
    return any(pattern.search(text) for pattern in INJECTION_PATTERNS)


def sanitize_untrusted_text(text: str | None, max_length: int = 300) -> tuple[str, bool]:
    """Flag and safely clean untrusted restaurant descriptions before sending to an LLM."""
    if not text:
        return "", False
    cleaned = " ".join(text.strip().split())
    flagged = detect_prompt_injection(cleaned)
    if len(cleaned) > max_length:
        cleaned = cleaned[: max_length - 3] + "..."
    return cleaned, flagged
