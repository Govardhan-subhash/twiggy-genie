"""Time-of-day (IST) and live city weather helper for contextual food suggestions (Bonus)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

IST = timezone(timedelta(hours=5, minutes=30))

CITY_COORDS: dict[str, tuple[float, float]] = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}


def get_meal_slot(now: datetime | None = None) -> tuple[str, str]:
    """Return (meal_slot_label, recommended_cuisine_hint) for the current IST hour."""
    ist_now = (now or datetime.now(IST)).astimezone(IST)
    hour = ist_now.hour
    if 6 <= hour < 11:
        return "Breakfast", "South Indian"
    if 11 <= hour < 16:
        return "Lunch", "North Indian"
    if 16 <= hour < 19:
        return "Evening Snacks", "Street Food"
    if 19 <= hour < 23:
        return "Dinner", "Biryani"
    return "Late Night", "Chinese"


def fetch_city_weather(city: str) -> dict[str, Any] | None:
    """Fetch current temperature and weather condition from Open-Meteo (no API key required)."""
    coords = CITY_COORDS.get(city)
    if not coords:
        return None
    lat, lng = coords
    try:
        resp = httpx.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lng,
                "current": "temperature_2m,weather_code",
                "timezone": "Asia/Kolkata",
            },
            timeout=3.0,
        )
        resp.raise_for_status()
        current = resp.json().get("current") or {}
        temp = current.get("temperature_2m")
        code = current.get("weather_code", 0)
        condition = _wmo_description(code)
        return {"temperature_c": temp, "weather_code": code, "condition": condition}
    except Exception:
        return None


def _wmo_description(code: int) -> str:
    if code in {0, 1}:
        return "Clear"
    if code in {2, 3}:
        return "Cloudy"
    if code in {45, 48}:
        return "Foggy"
    if 51 <= code <= 67 or 80 <= code <= 82:
        return "Rainy"
    if code >= 95:
        return "Stormy"
    return "Mild"


def get_contextual_suggestion(city: str, now: datetime | None = None) -> dict[str, Any]:
    """Combine IST time of day and optional live weather into a safe search hint."""
    slot, slot_cuisine = get_meal_slot(now)
    weather = fetch_city_weather(city)
    recommended_cuisine = slot_cuisine
    spice_hint: str | None = None

    if weather:
        cond = weather.get("condition", "")
        temp = weather.get("temperature_c")
        if cond in {"Rainy", "Stormy"}:
            recommended_cuisine = "Street Food" if slot == "Evening Snacks" else "Biryani"
            spice_hint = "spicy"
            reason = f"{slot} in {city} ({temp}°C, {cond}) — warm, spicy comfort picks like {recommended_cuisine} fit best."
        elif isinstance(temp, (int, float)) and temp >= 32:
            recommended_cuisine = "Healthy" if slot != "Dinner" else "Desserts"
            spice_hint = "mild"
            reason = f"Warm {slot.lower()} in {city} ({temp}°C, {cond}) — lighter or refreshing {recommended_cuisine} picks fit well."
        else:
            reason = f"{slot} in {city} ({temp}°C, {cond}) — great time for {recommended_cuisine}."
    else:
        reason = f"{slot} time in {city} — great time for {recommended_cuisine}."

    return {
        "city": city,
        "meal_slot": slot,
        "weather": weather,
        "recommended_cuisine": recommended_cuisine,
        "spice_preference": spice_hint,
        "reason": reason,
        "suggested_prompt": f"Suggest {recommended_cuisine} food for {slot.lower()}",
    }
