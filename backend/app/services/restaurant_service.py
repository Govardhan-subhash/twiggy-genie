"""Restaurant search and menu retrieval backed by PostgreSQL queries."""

from __future__ import annotations

from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.normalization import normalize_allergens, normalize_city, normalize_diet
from app.models.restaurant import Dish, Restaurant
from app.models.user import User
from app.schemas.restaurant import (
    DishSchema,
    MenuResponse,
    RestaurantSummarySchema,
    SearchRestaurantsResponse,
)
from app.services.guardrails import (
    calculate_eta,
    check_dish_safety,
    check_restaurant_availability,
    sanitize_untrusted_text,
)


class NotFoundError(Exception):
    """Domain error when a requested restaurant or dish does not exist."""


def _dish_to_schema(
    dish: Dish,
    restaurant: Restaurant,
    user: User,
    extra_allergens: list[str] | None = None,
) -> DishSchema:
    profile = user.profile
    _, eta_minutes, _ = calculate_eta(
        restaurant.lat,
        restaurant.lng,
        dish.prep_minutes,
        profile.delivery_lat,
        profile.delivery_lng,
    )
    safe, reasons = check_dish_safety(
        dish.veg_type,
        dish.jain_friendly,
        dish.allergens,
        profile.diet,
        profile.allergens,
        extra_allergens=extra_allergens,
    )
    return DishSchema(
        id=dish.id,
        restaurant_id=dish.restaurant_id,
        name=dish.name,
        veg_type=dish.veg_type,
        jain_friendly=dish.jain_friendly,
        spice_level=dish.spice_level,
        allergens=list(dish.allergens or []),
        price=float(dish.price),
        prep_minutes=dish.prep_minutes,
        rating=float(dish.rating),
        estimated_eta_minutes=eta_minutes,
        safe_for_user=safe,
        safety_reasons=reasons,
    )


def _spice_matches(spice_level: int, preference: str | None) -> bool:
    if not preference:
        return True
    p = preference.strip().lower()
    if p in {"mild", "low", "not spicy", "non-spicy", "less spicy"}:
        return spice_level <= 2
    if p in {"medium", "moderate"}:
        return 2 <= spice_level <= 3
    if p in {"spicy", "hot", "very spicy", "high"}:
        return spice_level >= 3
    if p in {"extra spicy", "fiery"}:
        return spice_level >= 4
    try:
        target = int(p)
        return spice_level >= target
    except ValueError:
        return True


def search_restaurants_service(
    db: Session,
    user: User,
    city: str | None = None,
    cuisine: str | None = None,
    diet: str | None = None,
    jain_only: bool = False,
    max_budget: float | None = None,
    max_eta: int | None = None,
    min_rating: float | None = None,
    allergens: list[str] | None = None,
    spice_preference: str | None = None,
    query: str | None = None,
    nonveg_only: bool = False,
    only_open: bool = True,
    limit: int = 12,
    enforce_hours: bool | None = None,
) -> SearchRestaurantsResponse:
    """Search restaurants and filter dishes using authoritative PostgreSQL data and guardrails."""
    settings = get_settings()
    if enforce_hours is None:
        enforce_hours = settings.enforce_open_hours
    profile = user.profile
    effective_city = normalize_city(city or profile.city)
    effective_diet = normalize_diet(diet or profile.diet) or "veg"
    if jain_only:
        effective_diet = "jain"

    # Always enforce the user's profile allergens in addition to request-level exclusions.
    excluded_allergens = sorted(
        set(normalize_allergens(profile.allergens)).union(normalize_allergens(allergens))
    )

    rest_query = db.query(Restaurant).options(joinedload(Restaurant.dishes))
    if effective_city:
        rest_query = rest_query.filter(Restaurant.city.ilike(effective_city))
    if cuisine:
        rest_query = rest_query.filter(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
    if min_rating is not None:
        rest_query = rest_query.filter(Restaurant.rating >= min_rating)
    if only_open:
        rest_query = rest_query.filter(Restaurant.is_open.is_(True))

    restaurants = rest_query.order_by(Restaurant.rating.desc()).all()

    # Ignore generic meal/diet filler phrases so searches like "vegetarian food" or
    # "lunch" don't accidentally filter out real dishes via substring matching.
    _GENERIC_QUERY_WORDS = {
        "food", "meal", "lunch", "dinner", "breakfast", "snack", "snacks",
        "veg", "vegetarian", "nonveg", "non-veg", "jain", "eggetarian",
        "spicy", "mild", "hot", "light", "delicious", "nice", "good", "something",
        "south", "north", "indian", "chinese", "seafood", "healthy", "street",
        "cheaper", "dish", "dishes", "option", "options", "item", "items",
    }
    raw_keyword = (query or "").strip().lower()
    if raw_keyword and all(tok in _GENERIC_QUERY_WORDS for tok in raw_keyword.split()):
        keyword = ""
    else:
        keyword = raw_keyword
    results: list[RestaurantSummarySchema] = []
    eta_missing_note: str | None = None

    for restaurant in restaurants:
        available_now, availability_reason = check_restaurant_availability(
            restaurant.is_open,
            restaurant.open_hours,
            enforce_hours=enforce_hours,
        )
        if only_open and not available_now:
            continue

        safe_desc, flagged_injection = sanitize_untrusted_text(restaurant.description)
        matching_dishes: list[DishSchema] = []

        for dish in restaurant.dishes:
            # Mandatory diet + allergen filtering in backend code
            safe, _ = check_dish_safety(
                dish.veg_type,
                dish.jain_friendly,
                dish.allergens,
                effective_diet,
                excluded_allergens,
            )
            if not safe:
                continue

            if nonveg_only and dish.veg_type != "nonveg":
                continue

            if max_budget is not None and dish.price > max_budget:
                continue

            if not _spice_matches(dish.spice_level, spice_preference):
                continue

            if keyword and keyword not in dish.name.lower() and keyword not in restaurant.cuisine.lower() and keyword not in restaurant.name.lower():
                continue

            distance_km, eta_minutes, note = calculate_eta(
                restaurant.lat,
                restaurant.lng,
                dish.prep_minutes,
                profile.delivery_lat,
                profile.delivery_lng,
            )
            if eta_minutes is None:
                eta_missing_note = note
            if max_eta is not None:
                if eta_minutes is not None:
                    if eta_minutes > max_eta:
                        continue
                else:
                    # Without customer coordinates, exact travel time is unknown;
                    # exclude dishes whose prep time alone already exceeds max_eta,
                    # and keep eta_missing_note explaining that coordinates are needed.
                    if dish.prep_minutes > max_eta:
                        continue

            matching_dishes.append(
                DishSchema(
                    id=dish.id,
                    restaurant_id=dish.restaurant_id,
                    name=dish.name,
                    veg_type=dish.veg_type,
                    jain_friendly=dish.jain_friendly,
                    spice_level=dish.spice_level,
                    allergens=list(dish.allergens or []),
                    price=float(dish.price),
                    prep_minutes=dish.prep_minutes,
                    rating=float(dish.rating),
                    estimated_eta_minutes=eta_minutes,
                    safe_for_user=True,
                    safety_reasons=[],
                )
            )

        if not matching_dishes:
            continue

        # Sort matching dishes by rating desc, then price asc
        matching_dishes.sort(key=lambda d: (-d.rating, d.price))
        min_prep = min(d.prep_minutes for d in matching_dishes)
        distance_km, eta_minutes, eta_note = calculate_eta(
            restaurant.lat,
            restaurant.lng,
            min_prep,
            profile.delivery_lat,
            profile.delivery_lng,
        )

        results.append(
            RestaurantSummarySchema(
                id=restaurant.id,
                name=restaurant.name,
                city=restaurant.city,
                cuisine=restaurant.cuisine,
                description=safe_desc,
                lat=restaurant.lat,
                lng=restaurant.lng,
                rating=float(restaurant.rating),
                open_hours=restaurant.open_hours,
                is_open=restaurant.is_open,
                available_now=available_now,
                availability_reason=availability_reason,
                price_band=restaurant.price_band,
                distance_km=distance_km,
                estimated_eta_minutes=eta_minutes,
                eta_note=eta_note,
                matching_dishes=matching_dishes[:6],
                contains_untrusted_instruction_text=flagged_injection,
            )
        )

        if len(results) >= limit:
            break

    applied_filters = {
        "city": effective_city,
        "cuisine": cuisine,
        "diet": effective_diet,
        "max_budget": max_budget,
        "max_eta": max_eta,
        "min_rating": min_rating,
        "excluded_allergens": excluded_allergens,
        "spice_preference": spice_preference,
        "query": query,
        "nonveg_only": nonveg_only,
        "only_open": only_open,
    }
    return SearchRestaurantsResponse(
        total_restaurants=len(results),
        restaurants=results,
        applied_filters=applied_filters,
        eta_note=eta_missing_note,
    )


def get_menu_service(db: Session, user: User, restaurant_id: str) -> MenuResponse:
    """Return full restaurant details and its menu annotated with user safety checks."""
    restaurant = (
        db.query(Restaurant)
        .options(joinedload(Restaurant.dishes))
        .filter(Restaurant.id == restaurant_id.strip().upper())
        .first()
    )
    if not restaurant:
        raise NotFoundError(f"Restaurant '{restaurant_id}' not found.")

    available_now, availability_reason = check_restaurant_availability(
        restaurant.is_open,
        restaurant.open_hours,
        enforce_hours=get_settings().enforce_open_hours,
    )
    safe_desc, flagged_injection = sanitize_untrusted_text(restaurant.description)
    dishes = sorted(
        [_dish_to_schema(d, restaurant, user) for d in restaurant.dishes],
        key=lambda d: (-d.rating, d.price),
    )

    min_prep = min((d.prep_minutes for d in dishes), default=20)
    distance_km, eta_minutes, eta_note = calculate_eta(
        restaurant.lat,
        restaurant.lng,
        min_prep,
        user.profile.delivery_lat,
        user.profile.delivery_lng,
    )

    summary = RestaurantSummarySchema(
        id=restaurant.id,
        name=restaurant.name,
        city=restaurant.city,
        cuisine=restaurant.cuisine,
        description=safe_desc,
        lat=restaurant.lat,
        lng=restaurant.lng,
        rating=float(restaurant.rating),
        open_hours=restaurant.open_hours,
        is_open=restaurant.is_open,
        available_now=available_now,
        availability_reason=availability_reason,
        price_band=restaurant.price_band,
        distance_km=distance_km,
        estimated_eta_minutes=eta_minutes,
        eta_note=eta_note,
        matching_dishes=[],
        contains_untrusted_instruction_text=flagged_injection,
    )
    return MenuResponse(restaurant=summary, dishes=dishes, total_dishes=len(dishes))
