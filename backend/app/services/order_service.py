"""Authoritative order preview, confirmation snapshot, atomic placement, tracking, and cancellation."""

from __future__ import annotations

import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.models.cart import Cart
from app.models.order import Order, OrderConfirmation, OrderItem
from app.models.restaurant import Dish, Restaurant
from app.models.user import User
from app.schemas.order import (
    CancelOrderResponse,
    OrderItemResponse,
    OrderPreviewItemSchema,
    OrderPreviewResponse,
    OrderResponse,
)
from app.services.cart_service import calculate_bill, get_or_create_cart
from app.services.guardrails import (
    calculate_eta,
    check_dish_safety,
    check_restaurant_availability,
)
from app.simulator.order_simulator import (
    CANCELLABLE_STATUSES,
    build_status_history,
    compute_current_status,
)


class OrderError(Exception):
    """Domain error for preview, placement, tracking, and cancellation failures."""

    def __init__(self, message: str, status_code: int = 400, error_code: str = "ORDER_ERROR"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _build_snapshot_hash(restaurant_id: str, items_snapshot: list[dict], total_amount: float) -> str:
    """Compute a deterministic SHA-256 hash of the cart contents and backend total."""
    canonical = json.dumps(
        {
            "restaurant_id": restaurant_id,
            "items": sorted(items_snapshot, key=lambda x: x["dish_id"]),
            "total_amount": round(float(total_amount), 2),
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _validate_cart_for_order(db: Session, user: User, cart: Cart):
    """Validate cart non-empty, restaurant open, and every dish safe for user."""
    if not cart.items or not cart.restaurant_id:
        raise OrderError("Your cart is empty. Add at least one dish before previewing an order.", 400, "EMPTY_CART")

    restaurant = db.query(Restaurant).filter(Restaurant.id == cart.restaurant_id).first()
    if not restaurant:
        raise OrderError("Restaurant no longer exists.", 404, "RESTAURANT_NOT_FOUND")

    available, avail_reason = check_restaurant_availability(
        restaurant.is_open,
        restaurant.open_hours,
        enforce_hours=get_settings().enforce_open_hours,
    )
    if not available:
        raise OrderError(
            f"Cannot order from '{restaurant.name}': {avail_reason}",
            400,
            "RESTAURANT_CLOSED",
        )

    dish_ids = [i.dish_id for i in cart.items]
    dishes = db.query(Dish).filter(Dish.id.in_(dish_ids)).all()
    dish_map = {d.id: d for d in dishes}

    preview_items: list[dict] = []
    subtotal = 0.0
    max_prep = 0

    for item in cart.items:
        dish = dish_map.get(item.dish_id)
        if not dish:
            raise OrderError(f"Dish '{item.dish_id}' is no longer available.", 400, "DISH_UNAVAILABLE")
        if dish.restaurant_id != restaurant.id:
            raise OrderError("Cart contains dishes from multiple restaurants.", 400, "MIXED_RESTAURANTS")
        if item.quantity <= 0:
            raise OrderError("Cart item quantity must be positive.", 400, "INVALID_QUANTITY")

        safe, reasons = check_dish_safety(
            dish.veg_type,
            dish.jain_friendly,
            dish.allergens,
            cart.dietary_override or user.profile.diet,
            user.profile.allergens,
        )
        if not safe:
            raise OrderError(
                f"Guardrail blocked '{dish.name}': {' '.join(reasons)}",
                400,
                "SAFETY_VIOLATION",
            )

        line_total = round(float(dish.price) * item.quantity, 2)
        subtotal += line_total
        max_prep = max(max_prep, dish.prep_minutes)
        preview_items.append(
            {
                "dish_id": dish.id,
                "dish_name": dish.name,
                "unit_price": float(dish.price),
                "quantity": item.quantity,
                "line_total": line_total,
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "spice_level": dish.spice_level,
                "allergens": list(dish.allergens or []),
            }
        )

    subtotal = round(subtotal, 2)
    delivery_fee, tax, total_amount = calculate_bill(subtotal)
    _, eta_minutes, eta_note = calculate_eta(
        restaurant.lat,
        restaurant.lng,
        max_prep,
        user.profile.delivery_lat,
        user.profile.delivery_lng,
    )
    snapshot_hash = _build_snapshot_hash(restaurant.id, preview_items, total_amount)
    return restaurant, preview_items, subtotal, delivery_fee, tax, total_amount, eta_minutes, eta_note, snapshot_hash


def preview_order_service(db: Session, user: User) -> OrderPreviewResponse:
    """Validate the user's cart and issue a unique, expiring, snapshot-bound confirmation ID."""
    cart = get_or_create_cart(db, user.id)
    (
        restaurant,
        preview_items,
        subtotal,
        delivery_fee,
        tax,
        total_amount,
        eta_minutes,
        eta_note,
        snapshot_hash,
    ) = _validate_cart_for_order(db, user, cart)

    settings = get_settings()
    now = _utcnow()
    expires_at = now + timedelta(minutes=settings.confirmation_expiry_minutes)
    high_value = total_amount > settings.high_value_approval_threshold_inr
    confirmation_id = f"CNF-{secrets.token_hex(8).upper()}"

    confirmation = OrderConfirmation(
        id=confirmation_id,
        user_id=user.id,
        cart_id=cart.id,
        cart_version=cart.version,
        restaurant_id=restaurant.id,
        snapshot_hash=snapshot_hash,
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        tax=tax,
        total_amount=total_amount,
        eta_minutes=eta_minutes,
        eta_note=eta_note,
        high_value_approval_required=high_value,
        expires_at=expires_at,
        created_at=now,
    )
    db.add(confirmation)
    db.commit()

    high_value_msg = None
    if high_value:
        high_value_msg = (
            f"This order total (₹{total_amount:.2f}) exceeds ₹{settings.high_value_approval_threshold_inr:.0f}. "
            "Please double-check the items and provide explicit confirmation before placing."
        )

    return OrderPreviewResponse(
        confirmation_id=confirmation_id,
        expires_at=expires_at,
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        cart_version=cart.version,
        items=[OrderPreviewItemSchema(**item) for item in preview_items],
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        tax=tax,
        total_amount=total_amount,
        delivery_address=user.profile.delivery_address,
        eta_minutes=eta_minutes,
        eta_note=eta_note,
        high_value_approval_required=high_value,
        high_value_message=high_value_msg,
        requires_explicit_approval=True,
        message=(
            f"Order preview ready from {restaurant.name}. Total: ₹{total_amount:.2f}. "
            f"Confirmation ID expires at {expires_at.isoformat()}. Please confirm to place the order."
        ),
    )


def _serialize_order(db: Session, order: Order) -> OrderResponse:
    """Refresh deterministic status from persisted timestamp and serialize order."""
    computed_status = compute_current_status(order.placed_at, order.status)
    if computed_status != order.status:
        order.status = computed_status
        order.updated_at = _utcnow()
        db.commit()
        db.refresh(order)

    history = build_status_history(order.placed_at, order.status, order.cancelled_at)
    return OrderResponse(
        order_id=order.id,
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant_name,
        status=order.status,
        status_history=history,
        items=[
            OrderItemResponse(
                dish_id=i.dish_id,
                dish_name=i.dish_name,
                unit_price=float(i.unit_price),
                quantity=i.quantity,
                line_total=float(i.line_total),
                veg_type=i.veg_type,
                jain_friendly=i.jain_friendly,
                spice_level=i.spice_level,
                allergens=list(i.allergens or []),
            )
            for i in order.items
        ],
        subtotal=float(order.subtotal),
        delivery_fee=float(order.delivery_fee),
        tax=float(order.tax),
        total_amount=float(order.total_amount),
        delivery_address=order.delivery_address,
        eta_minutes=order.eta_minutes,
        eta_note=order.eta_note,
        placed_at=_ensure_utc(order.placed_at),
        updated_at=_ensure_utc(order.updated_at),
        cancelled_at=_ensure_utc(order.cancelled_at) if order.cancelled_at else None,
        cancellation_reason=order.cancellation_reason,
        can_cancel=order.status in CANCELLABLE_STATUSES,
    )


def place_order_service(db: Session, user: User, confirmation_id: str) -> OrderResponse:
    """Atomically validate confirmation, re-check all guardrails, create order, and consume confirmation."""
    cleaned_id = (confirmation_id or "").strip().upper()
    if not cleaned_id:
        raise OrderError("confirmation_id is required.", 400, "MISSING_CONFIRMATION")

    # Lock row on PostgreSQL to prevent concurrent replay races.
    bind = db.get_bind()
    query = db.query(OrderConfirmation).filter(OrderConfirmation.id == cleaned_id)
    if bind.dialect.name == "postgresql":
        query = query.with_for_update()
    confirmation = query.first()

    if not confirmation:
        raise OrderError("Confirmation ID is invalid or does not exist.", 404, "INVALID_CONFIRMATION")

    if confirmation.user_id != user.id:
        raise OrderError("This confirmation ID does not belong to the authenticated user.", 403, "FORBIDDEN_CONFIRMATION")

    if confirmation.consumed_at is not None:
        raise OrderError(
            "This confirmation ID has already been used. Please request a new order preview.",
            409,
            "CONFIRMATION_REUSED",
        )

    now = _utcnow()
    if _ensure_utc(confirmation.expires_at) < now:
        raise OrderError(
            "This confirmation ID has expired. Please call preview_order again.",
            400,
            "CONFIRMATION_EXPIRED",
        )

    cart = (
        db.query(Cart)
        .options(joinedload(Cart.items))
        .filter(Cart.id == confirmation.cart_id, Cart.user_id == user.id)
        .first()
    )
    if not cart or not cart.items:
        raise OrderError("Cart is empty or has changed since preview.", 400, "CART_CHANGED")

    if cart.version != confirmation.cart_version:
        raise OrderError(
            "Your cart was modified after the preview was created. Please preview the order again.",
            409,
            "CART_MODIFIED",
        )

    # Authoritatively re-validate restaurant open status, diet, allergens, and prices.
    (
        restaurant,
        preview_items,
        subtotal,
        delivery_fee,
        tax,
        total_amount,
        eta_minutes,
        eta_note,
        snapshot_hash,
    ) = _validate_cart_for_order(db, user, cart)

    if snapshot_hash != confirmation.snapshot_hash or round(total_amount, 2) != round(confirmation.total_amount, 2):
        raise OrderError(
            "Order snapshot or total no longer matches the preview. Please preview the order again.",
            409,
            "SNAPSHOT_MISMATCH",
        )

    order_id = f"ORD-{secrets.token_hex(4).upper()}"
    order = Order(
        id=order_id,
        user_id=user.id,
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        status="PLACED",
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        tax=tax,
        total_amount=total_amount,
        delivery_address=user.profile.delivery_address,
        delivery_lat=user.profile.delivery_lat,
        delivery_lng=user.profile.delivery_lng,
        eta_minutes=eta_minutes,
        eta_note=eta_note,
        placed_at=now,
        updated_at=now,
    )
    db.add(order)
    db.flush()

    for item in preview_items:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=item["dish_id"],
                dish_name=item["dish_name"],
                unit_price=item["unit_price"],
                quantity=item["quantity"],
                line_total=item["line_total"],
                veg_type=item["veg_type"],
                jain_friendly=item["jain_friendly"],
                spice_level=item["spice_level"],
                allergens=item["allergens"],
            )
        )

    # Consume confirmation and clear cart atomically in the same transaction.
    confirmation.consumed_at = now
    confirmation.consumed_order_id = order.id
    for ci in list(cart.items):
        db.delete(ci)
    cart.restaurant_id = None
    cart.dietary_override = None
    cart.version += 1

    db.commit()
    db.refresh(order)
    return _serialize_order(db, order)


def track_order_service(db: Session, user: User, order_id: str) -> OrderResponse:
    order = (
        db.query(Order)
        .options(joinedload(Order.items))
        .filter(Order.id == order_id.strip().upper())
        .first()
    )
    if not order:
        raise OrderError(f"Order '{order_id}' not found.", 404, "ORDER_NOT_FOUND")
    if order.user_id != user.id:
        raise OrderError("You are not authorized to access this order.", 403, "FORBIDDEN_ORDER")
    return _serialize_order(db, order)


def list_orders_service(db: Session, user: User) -> list[OrderResponse]:
    orders = (
        db.query(Order)
        .options(joinedload(Order.items))
        .filter(Order.user_id == user.id)
        .order_by(Order.placed_at.desc())
        .all()
    )
    return [_serialize_order(db, order) for order in orders]


def cancel_order_service(
    db: Session,
    user: User,
    order_id: str,
    reason: str = "Cancelled by user",
) -> CancelOrderResponse:
    order = (
        db.query(Order)
        .options(joinedload(Order.items))
        .filter(Order.id == order_id.strip().upper())
        .first()
    )
    if not order:
        raise OrderError(f"Order '{order_id}' not found.", 404, "ORDER_NOT_FOUND")
    if order.user_id != user.id:
        raise OrderError("You are not authorized to cancel this order.", 403, "FORBIDDEN_ORDER")

    current_status = compute_current_status(order.placed_at, order.status)
    if current_status == "CANCELLED":
        serialized = _serialize_order(db, order)
        return CancelOrderResponse(
            order_id=order.id,
            status="CANCELLED",
            cancelled=True,
            message="Order was already cancelled.",
            order=serialized,
        )

    if current_status not in CANCELLABLE_STATUSES:
        raise OrderError(
            f"Order cannot be cancelled once it is '{current_status}'.",
            400,
            "CANNOT_CANCEL",
        )

    now = _utcnow()
    order.status = "CANCELLED"
    order.cancelled_at = now
    order.updated_at = now
    order.cancellation_reason = (reason or "Cancelled by user")[:300]
    db.commit()
    db.refresh(order)

    serialized = _serialize_order(db, order)
    return CancelOrderResponse(
        order_id=order.id,
        status="CANCELLED",
        cancelled=True,
        message=f"Order {order.id} has been cancelled.",
        order=serialized,
    )


def get_user_order_preferences(db: Session, user_id: int, limit_orders: int = 10) -> dict:
    """Summarize a user's favorite restaurant & dishes from past non-cancelled orders (G2)."""
    orders = (
        db.query(Order)
        .options(joinedload(Order.items))
        .filter(Order.user_id == user_id, Order.status != "CANCELLED")
        .order_by(Order.placed_at.desc())
        .limit(limit_orders)
        .all()
    )
    if not orders:
        return {"has_history": False, "usual_restaurant_id": None, "usual_restaurant_name": None, "usual_dishes": []}

    rest_counts: dict[str, dict] = {}
    dish_counts: dict[str, dict] = {}
    for order in orders:
        rc = rest_counts.setdefault(
            order.restaurant_id,
            {"restaurant_id": order.restaurant_id, "restaurant_name": order.restaurant_name, "count": 0},
        )
        rc["count"] += 1
        for item in order.items:
            dc = dish_counts.setdefault(
                item.dish_id,
                {
                    "dish_id": item.dish_id,
                    "dish_name": item.dish_name,
                    "restaurant_id": order.restaurant_id,
                    "restaurant_name": order.restaurant_name,
                    "count": 0,
                },
            )
            dc["count"] += item.quantity

    top_rest = max(rest_counts.values(), key=lambda x: x["count"])
    top_dishes = sorted(dish_counts.values(), key=lambda x: -x["count"])[:4]
    return {
        "has_history": True,
        "usual_restaurant_id": top_rest["restaurant_id"],
        "usual_restaurant_name": top_rest["restaurant_name"],
        "usual_dishes": top_dishes,
    }
