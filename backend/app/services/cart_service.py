"""Single-restaurant cart management with backend totals and safety guardrails."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.normalization import normalize_diet
from app.models.cart import Cart, CartItem, DietaryConsent
from app.models.restaurant import Dish, Restaurant
from app.models.user import User
from app.schemas.cart import CartItemSchema, CartResponse
from app.services.guardrails import (
    calculate_eta,
    check_dish_safety,
    check_restaurant_availability,
)


class CartError(Exception):
    """Domain error for cart operations (diet/allergen/closed/restaurant mismatch)."""

    def __init__(
        self,
        message: str,
        status_code: int = 400,
        error_code: str = "CART_ERROR",
        details: dict | None = None,
    ):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        self.details = details or {}


def get_or_create_cart(db: Session, user_id: int) -> Cart:
    cart = (
        db.query(Cart)
        .options(joinedload(Cart.items))
        .filter(Cart.user_id == user_id)
        .first()
    )
    if not cart:
        cart = Cart(user_id=user_id, restaurant_id=None, version=1)
        db.add(cart)
        db.flush()
    return cart


def calculate_bill(subtotal: float) -> tuple[float, float, float]:
    """Return (delivery_fee, tax, total_amount) using backend configuration."""
    if subtotal <= 0:
        return 0.0, 0.0, 0.0
    settings = get_settings()
    delivery_fee = round(float(settings.delivery_fee_inr), 2)
    tax = round(subtotal * (settings.tax_rate_percent / 100.0), 2)
    total = round(subtotal + delivery_fee + tax, 2)
    return delivery_fee, tax, total


def _serialize_cart(db: Session, user: User, cart: Cart, message: str | None = None) -> CartResponse:
    if not cart.items:
        return CartResponse(
            cart_id=cart.id,
            cart_version=cart.version,
            restaurant_id=None,
            restaurant_name=None,
            restaurant_is_open=None,
            dietary_override=None,
            items=[],
            item_count=0,
            subtotal=0.0,
            delivery_fee=0.0,
            tax=0.0,
            total_amount=0.0,
            eta_minutes=None,
            eta_note=None,
            high_value_approval_required=False,
            message=message or "Your cart is empty.",
        )

    dish_ids = [item.dish_id for item in cart.items]
    dishes = db.query(Dish).filter(Dish.id.in_(dish_ids)).all()
    dish_map = {d.id: d for d in dishes}
    restaurant = db.query(Restaurant).filter(Restaurant.id == cart.restaurant_id).first() if cart.restaurant_id else None

    item_schemas: list[CartItemSchema] = []
    subtotal = 0.0
    max_prep = 0
    total_qty = 0

    for item in cart.items:
        dish = dish_map.get(item.dish_id)
        if not dish:
            continue
        line_total = round(float(dish.price) * item.quantity, 2)
        subtotal += line_total
        max_prep = max(max_prep, dish.prep_minutes)
        total_qty += item.quantity
        item_schemas.append(
            CartItemSchema(
                dish_id=dish.id,
                dish_name=dish.name,
                unit_price=float(dish.price),
                quantity=item.quantity,
                line_total=line_total,
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                spice_level=dish.spice_level,
                allergens=list(dish.allergens or []),
                prep_minutes=dish.prep_minutes,
            )
        )

    subtotal = round(subtotal, 2)
    delivery_fee, tax, total_amount = calculate_bill(subtotal)
    settings = get_settings()

    eta_minutes = None
    eta_note = None
    if restaurant:
        _, eta_minutes, eta_note = calculate_eta(
            restaurant.lat,
            restaurant.lng,
            max_prep,
            user.profile.delivery_lat,
            user.profile.delivery_lng,
        )

    return CartResponse(
        cart_id=cart.id,
        cart_version=cart.version,
        restaurant_id=restaurant.id if restaurant else cart.restaurant_id,
        restaurant_name=restaurant.name if restaurant else None,
        restaurant_is_open=restaurant.is_open if restaurant else None,
        dietary_override=cart.dietary_override,
        items=item_schemas,
        item_count=total_qty,
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        tax=tax,
        total_amount=total_amount,
        eta_minutes=eta_minutes,
        eta_note=eta_note,
        high_value_approval_required=total_amount > settings.high_value_approval_threshold_inr,
        message=message,
    )


def view_cart_service(db: Session, user: User) -> CartResponse:
    cart = get_or_create_cart(db, user.id)
    db.commit()
    db.refresh(cart)
    return _serialize_cart(db, user, cart)


def add_to_cart_service(
    db: Session,
    user: User,
    dish_id: str,
    quantity: int = 1,
    clear_existing_cart: bool = False,
    dietary_consent_id: str | None = None,
    replace_quantity: bool = False,
) -> CartResponse:
    """Validate dish safety, restaurant availability, and single-restaurant cart rule."""
    if quantity <= 0:
        raise CartError("Quantity must be a positive integer.", status_code=400, error_code="INVALID_QUANTITY")

    dish = db.query(Dish).filter(Dish.id == dish_id.strip().upper()).first()
    if not dish:
        raise CartError(f"Dish '{dish_id}' was not found.", status_code=404, error_code="DISH_NOT_FOUND")

    restaurant = db.query(Restaurant).filter(Restaurant.id == dish.restaurant_id).first()
    if not restaurant:
        raise CartError("Restaurant for this dish was not found.", status_code=404, error_code="RESTAURANT_NOT_FOUND")

    available, avail_reason = check_restaurant_availability(
        restaurant.is_open,
        restaurant.open_hours,
        enforce_hours=get_settings().enforce_open_hours,
    )
    if not available:
        raise CartError(
            f"Cannot add items from '{restaurant.name}': {avail_reason}",
            status_code=400,
            error_code="RESTAURANT_CLOSED",
        )

    cart = get_or_create_cart(db, user.id)
    cart_diet = cart.dietary_override if cart.items and not clear_existing_cart else None
    effective_diet = cart_diet or user.profile.diet
    safe, reasons = check_dish_safety(
        dish.veg_type,
        dish.jain_friendly,
        dish.allergens,
        effective_diet,
        user.profile.allergens,
    )
    consent: DietaryConsent | None = None
    if not safe and dietary_consent_id:
        consent_query = db.query(DietaryConsent).filter(
            DietaryConsent.id == dietary_consent_id,
            DietaryConsent.user_id == user.id,
        )
        if db.get_bind().dialect.name == "postgresql":
            consent_query = consent_query.with_for_update()
        consent = consent_query.first()
        if consent:
            expires_at = consent.expires_at
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if consent.consumed_at is not None or expires_at <= datetime.now(timezone.utc):
                consent = None

        if consent:
            consent_diet = normalize_diet(consent.requested_diet)
            safe, reasons = check_dish_safety(
                dish.veg_type,
                dish.jain_friendly,
                dish.allergens,
                consent_diet,
                user.profile.allergens,
            )
    if not safe:
        raise CartError(
            (
                "Dietary consent is invalid or expired. Please confirm the requested diet again."
                if dietary_consent_id and not consent
                else f"Guardrail blocked '{dish.name}': {' '.join(reasons)}"
            ),
            status_code=400,
            error_code="SAFETY_VIOLATION",
            details={"dish_id": dish.id, "reasons": reasons},
        )

    # Single-restaurant cart enforcement
    if cart.items and cart.restaurant_id and cart.restaurant_id != restaurant.id:
        existing_rest = db.query(Restaurant).filter(Restaurant.id == cart.restaurant_id).first()
        existing_name = existing_rest.name if existing_rest else cart.restaurant_id
        if not clear_existing_cart:
            return CartResponse(
                **_serialize_cart(
                    db,
                    user,
                    cart,
                    message=(
                        f"Your cart already contains items from {existing_name}. "
                        f"Would you like to clear it and start a new cart from {restaurant.name}?"
                    ),
                ).model_dump(exclude={"restaurant_conflict", "existing_restaurant_id", "existing_restaurant_name"}),
                restaurant_conflict=True,
                existing_restaurant_id=cart.restaurant_id,
                existing_restaurant_name=existing_name,
            )
        # User explicitly consented to clear existing cart
        for old_item in list(cart.items):
            db.delete(old_item)
        cart.items.clear()
        cart.restaurant_id = None
        cart.dietary_override = None
        db.flush()

    if not cart.items:
        cart.dietary_override = None
    if consent:
        cart.dietary_override = normalize_diet(consent.requested_diet)
        consent.consumed_at = datetime.now(timezone.utc)
        consent.cart_id = cart.id

    cart.restaurant_id = restaurant.id
    existing_item = next((i for i in cart.items if i.dish_id == dish.id), None)
    if existing_item:
        existing_item.quantity = quantity if replace_quantity else (existing_item.quantity + quantity)
    else:
        db.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=quantity))

    # Increment version so any prior OrderConfirmation is automatically invalidated.
    cart.version += 1
    db.commit()
    db.refresh(cart)

    return _serialize_cart(
        db,
        user,
        cart,
        message=f"Added {quantity}x {dish.name} from {restaurant.name}.",
    )


def update_cart_item_service(db: Session, user: User, dish_id: str, quantity: int) -> CartResponse:
    """Update item quantity or remove it when quantity is 0."""
    if quantity < 0:
        raise CartError("Quantity cannot be negative.", status_code=400, error_code="INVALID_QUANTITY")

    cart = get_or_create_cart(db, user.id)
    normalized_dish_id = dish_id.strip().upper()
    target = next((i for i in cart.items if i.dish_id == normalized_dish_id), None)
    if not target:
        raise CartError(f"Dish '{dish_id}' is not in your cart.", status_code=404, error_code="ITEM_NOT_IN_CART")

    if quantity == 0:
        db.delete(target)
        remaining = [i for i in cart.items if i.dish_id != normalized_dish_id]
        if not remaining:
            cart.restaurant_id = None
            cart.dietary_override = None
        msg = f"Removed {normalized_dish_id} from cart."
    else:
        target.quantity = quantity
        msg = f"Updated {normalized_dish_id} quantity to {quantity}."

    cart.version += 1
    db.commit()
    db.refresh(cart)
    return _serialize_cart(db, user, cart, message=msg)


def remove_from_cart_service(db: Session, user: User, dish_id: str) -> CartResponse:
    return update_cart_item_service(db, user, dish_id, quantity=0)


def clear_cart_service(db: Session, user: User) -> CartResponse:
    cart = get_or_create_cart(db, user.id)
    for item in list(cart.items):
        db.delete(item)
    cart.restaurant_id = None
    cart.dietary_override = None
    cart.version += 1
    db.commit()
    db.refresh(cart)
    return _serialize_cart(db, user, cart, message="Cart cleared.")
