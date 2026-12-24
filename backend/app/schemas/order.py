"""Pydantic schemas for order preview, placement, tracking, and cancellation."""

from datetime import datetime
from pydantic import BaseModel, Field


class OrderPreviewItemSchema(BaseModel):
    dish_id: str
    dish_name: str
    unit_price: float
    quantity: int
    line_total: float
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str] = Field(default_factory=list)


class OrderPreviewResponse(BaseModel):
    confirmation_id: str
    expires_at: datetime
    restaurant_id: str
    restaurant_name: str
    cart_version: int
    items: list[OrderPreviewItemSchema]
    subtotal: float
    delivery_fee: float
    tax: float
    total_amount: float
    delivery_address: str | None = None
    eta_minutes: int | None = None
    eta_note: str | None = None
    high_value_approval_required: bool = False
    high_value_message: str | None = None
    requires_explicit_approval: bool = True
    message: str


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(..., min_length=1, max_length=64)


class OrderItemResponse(BaseModel):
    dish_id: str
    dish_name: str
    unit_price: float
    quantity: int
    line_total: float
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str] = Field(default_factory=list)


class OrderResponse(BaseModel):
    order_id: str
    restaurant_id: str
    restaurant_name: str
    status: str
    status_history: list[dict] = Field(default_factory=list)
    items: list[OrderItemResponse] = Field(default_factory=list)
    subtotal: float
    delivery_fee: float
    tax: float
    total_amount: float
    delivery_address: str | None = None
    eta_minutes: int | None = None
    eta_note: str | None = None
    placed_at: datetime
    updated_at: datetime
    cancelled_at: datetime | None = None
    cancellation_reason: str | None = None
    can_cancel: bool = False


class CancelOrderRequest(BaseModel):
    reason: str | None = Field(default="Cancelled by user", max_length=300)


class CancelOrderResponse(BaseModel):
    order_id: str
    status: str
    cancelled: bool
    message: str
    order: OrderResponse
