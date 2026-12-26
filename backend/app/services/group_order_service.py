"""Shared-link group ordering service (Bonus)."""

from __future__ import annotations

import secrets
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.models.group_order import GroupOrder, GroupOrderItem
from app.models.restaurant import Dish, Restaurant
from app.models.user import User
from app.services.cart_service import add_to_cart_service, calculate_bill, clear_cart_service
from app.services.guardrails import check_restaurant_availability


class GroupOrderError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _serialize_group(db: Session, group: GroupOrder) -> dict:
    host = db.query(User).options(joinedload(User.profile)).filter(User.id == group.host_user_id).first()
    host_name = host.profile.name if host and host.profile else "Host"
    items = [
        {
            "id": item.id,
            "participant_name": item.participant_name,
            "dish_id": item.dish_id,
            "dish_name": item.dish_name,
            "unit_price": float(item.unit_price),
            "quantity": item.quantity,
            "line_total": round(float(item.unit_price) * item.quantity, 2),
        }
        for item in group.items
    ]
    subtotal = round(sum(i["line_total"] for i in items), 2)
    delivery_fee, tax, total = calculate_bill(subtotal)
    participants = sorted({i["participant_name"] for i in items})
    return {
        "share_code": group.share_code,
        "host_user_id": group.host_user_id,
        "host_name": host_name,
        "restaurant_id": group.restaurant_id,
        "restaurant_name": group.restaurant_name,
        "status": group.status,
        "participants": participants,
        "items": items,
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "tax": tax,
        "total_amount": total,
        "created_at": group.created_at.isoformat(),
    }


def create_group_order_service(db: Session, user: User, restaurant_id: str) -> dict:
    restaurant = db.query(Restaurant).filter(Restaurant.id == restaurant_id.strip().upper()).first()
    if not restaurant:
        raise GroupOrderError(f"Restaurant '{restaurant_id}' not found.", 404)

    available, reason = check_restaurant_availability(
        restaurant.is_open,
        restaurant.open_hours,
        enforce_hours=get_settings().enforce_open_hours,
    )
    if not available:
        raise GroupOrderError(f"Cannot start a group order for '{restaurant.name}': {reason}", 400)

    existing_open = (
        db.query(GroupOrder)
        .options(joinedload(GroupOrder.items))
        .filter(
            GroupOrder.host_user_id == user.id,
            GroupOrder.restaurant_id == restaurant.id,
            GroupOrder.status == "OPEN",
        )
        .order_by(GroupOrder.id.desc())
        .first()
    )
    if existing_open:
        return _serialize_group(db, existing_open)

    code = f"GRP-{secrets.token_hex(4).upper()}"
    group = GroupOrder(
        share_code=code,
        host_user_id=user.id,
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        status="OPEN",
    )
    db.add(group)
    db.commit()
    db.refresh(group)
    return _serialize_group(db, group)


def get_group_order_service(db: Session, share_code: str) -> dict:
    group = (
        db.query(GroupOrder)
        .options(joinedload(GroupOrder.items))
        .filter(GroupOrder.share_code == share_code.strip().upper())
        .first()
    )
    if not group:
        raise GroupOrderError(f"Group order '{share_code}' not found.", 404)
    return _serialize_group(db, group)


def get_group_order_menu_service(db: Session, share_code: str) -> list[dict]:
    """Return read-only menu dishes for the shared group order's restaurant (Point 2)."""
    group = (
        db.query(GroupOrder)
        .filter(GroupOrder.share_code == share_code.strip().upper())
        .first()
    )
    if not group:
        raise GroupOrderError(f"Group order '{share_code}' not found.", 404)

    dishes = (
        db.query(Dish)
        .filter(Dish.restaurant_id == group.restaurant_id)
        .order_by(Dish.rating.desc(), Dish.price.asc())
        .all()
    )
    return [
        {
            "id": d.id,
            "restaurant_id": d.restaurant_id,
            "name": d.name,
            "veg_type": d.veg_type,
            "jain_friendly": d.jain_friendly,
            "spice_level": d.spice_level,
            "allergens": list(d.allergens or []),
            "price": float(d.price),
            "prep_minutes": d.prep_minutes,
            "rating": float(d.rating),
        }
        for d in dishes
    ]


def add_group_item_service(
    db: Session,
    share_code: str,
    participant_name: str,
    dish_id: str,
    quantity: int = 1,
) -> dict:
    if quantity <= 0:
        raise GroupOrderError("Quantity must be positive.", 400)
    clean_name = (participant_name or "").strip()[:80]
    if not clean_name:
        raise GroupOrderError("Please enter your name before adding an item.", 400)

    group = (
        db.query(GroupOrder)
        .options(joinedload(GroupOrder.items))
        .filter(GroupOrder.share_code == share_code.strip().upper())
        .first()
    )
    if not group:
        raise GroupOrderError(f"Group order '{share_code}' not found.", 404)
    if group.status != "OPEN":
        raise GroupOrderError("This group order has already been imported for checkout.", 400)

    dish = db.query(Dish).filter(Dish.id == dish_id.strip().upper()).first()
    if not dish:
        raise GroupOrderError(f"Dish '{dish_id}' not found.", 404)
    if dish.restaurant_id != group.restaurant_id:
        raise GroupOrderError(
            f"All group items must come from {group.restaurant_name} ({group.restaurant_id}).",
            400,
        )

    db.add(
        GroupOrderItem(
            group_order_id=group.id,
            participant_name=clean_name,
            dish_id=dish.id,
            dish_name=dish.name,
            unit_price=float(dish.price),
            quantity=quantity,
        )
    )
    db.commit()
    db.refresh(group)
    return _serialize_group(db, group)


def update_group_item_service(
    db: Session,
    share_code: str,
    item_id: int,
    quantity: int,
) -> dict:
    """Update quantity of a group item or remove it when quantity <= 0 (while OPEN)."""
    group = (
        db.query(GroupOrder)
        .options(joinedload(GroupOrder.items))
        .filter(GroupOrder.share_code == share_code.strip().upper())
        .first()
    )
    if not group:
        raise GroupOrderError(f"Group order '{share_code}' not found.", 404)
    if group.status != "OPEN":
        raise GroupOrderError("This group order has already been imported for checkout.", 400)

    target = next((i for i in group.items if i.id == item_id), None)
    if not target:
        raise GroupOrderError("Group order item not found.", 404)

    if quantity <= 0:
        db.delete(target)
    else:
        target.quantity = quantity
    db.commit()
    db.refresh(group)
    return _serialize_group(db, group)


def remove_group_item_service(db: Session, share_code: str, item_id: int) -> dict:
    return update_group_item_service(db, share_code=share_code, item_id=item_id, quantity=0)


def import_group_to_cart_service(db: Session, user: User, share_code: str) -> dict:
    group = (
        db.query(GroupOrder)
        .options(joinedload(GroupOrder.items))
        .filter(GroupOrder.share_code == share_code.strip().upper())
        .first()
    )
    if not group:
        raise GroupOrderError(f"Group order '{share_code}' not found.", 404)
    if group.host_user_id != user.id:
        raise GroupOrderError("Only the group order host can import items to checkout.", 403)
    if not group.items:
        raise GroupOrderError("Add at least one item to the group order before importing.", 400)

    # Aggregate quantities per dish and add via authoritative cart service (enforces host guardrails)
    qty_by_dish: dict[str, int] = {}
    for item in group.items:
        qty_by_dish[item.dish_id] = qty_by_dish.get(item.dish_id, 0) + item.quantity

    clear_cart_service(db, user)
    cart_resp = None
    for dish_id, qty in qty_by_dish.items():
        cart_resp = add_to_cart_service(db, user, dish_id=dish_id, quantity=qty, clear_existing_cart=True)

    group.status = "IMPORTED"
    db.commit()
    return {
        "group": _serialize_group(db, group),
        "cart": cart_resp.model_dump(mode="json") if cart_resp else None,
    }
