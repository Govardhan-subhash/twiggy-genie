"""Pydantic schemas for cart operations."""

from pydantic import BaseModel, Field


class AddToCartRequest(BaseModel):
    dish_id: str = Field(..., min_length=1, max_length=20)
    quantity: int = Field(default=1, ge=1, le=50)
    clear_existing_cart: bool = Field(
        default=False,
        description="Explicit user consent to clear items from another restaurant.",
    )


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(..., ge=0, le=50, description="Set to 0 to remove the item.")


class CartItemSchema(BaseModel):
    dish_id: str
    dish_name: str
    unit_price: float
    quantity: int
    line_total: float
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str] = Field(default_factory=list)
    prep_minutes: int


class CartResponse(BaseModel):
    cart_id: int | None = None
    cart_version: int = 1
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    restaurant_is_open: bool | None = None
    dietary_override: str | None = None
    items: list[CartItemSchema] = Field(default_factory=list)
    item_count: int = 0
    subtotal: float = 0.0
    delivery_fee: float = 0.0
    tax: float = 0.0
    total_amount: float = 0.0
    eta_minutes: int | None = None
    eta_note: str | None = None
    high_value_approval_required: bool = False
    message: str | None = None
    restaurant_conflict: bool = False
    existing_restaurant_id: str | None = None
    existing_restaurant_name: str | None = None
