"""Pydantic schemas for restaurants, dishes, menus, and search results."""

from pydantic import BaseModel, Field


class DishSchema(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str] = Field(default_factory=list)
    price: float
    prep_minutes: int
    rating: float
    estimated_eta_minutes: int | None = None
    safe_for_user: bool = True
    safety_reasons: list[str] = Field(default_factory=list)


class RestaurantSummarySchema(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    available_now: bool
    availability_reason: str | None = None
    price_band: int
    distance_km: float | None = None
    estimated_eta_minutes: int | None = None
    eta_note: str | None = None
    matching_dishes: list[DishSchema] = Field(default_factory=list)
    contains_untrusted_instruction_text: bool = False


class SearchRestaurantsResponse(BaseModel):
    total_restaurants: int
    restaurants: list[RestaurantSummarySchema]
    applied_filters: dict
    eta_note: str | None = None


class MenuResponse(BaseModel):
    restaurant: RestaurantSummarySchema
    dishes: list[DishSchema]
    total_dishes: int
