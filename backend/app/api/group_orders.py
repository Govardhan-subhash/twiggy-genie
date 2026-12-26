"""REST API endpoints for shared-link group orders (Bonus)."""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.services.cart_service import CartError
from app.services.group_order_service import (
    GroupOrderError,
    add_group_item_service,
    create_group_order_service,
    get_group_order_menu_service,
    get_group_order_service,
    import_group_to_cart_service,
    remove_group_item_service,
    update_group_item_service,
)

router = APIRouter(prefix="/api/group-orders", tags=["Group Orders"])


class CreateGroupOrderRequest(BaseModel):
    restaurant_id: str = Field(..., min_length=1, max_length=20)


class AddGroupItemRequest(BaseModel):
    participant_name: str = Field(..., min_length=1, max_length=80)
    dish_id: str = Field(..., min_length=1, max_length=20)
    quantity: int = Field(default=1, ge=1, le=50)


class UpdateGroupItemRequest(BaseModel):
    quantity: int = Field(..., ge=0, le=50)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_group_order(
    payload: CreateGroupOrderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return create_group_order_service(db, current_user, payload.restaurant_id)
    except GroupOrderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/{share_code}")
def get_group_order(share_code: str, db: Session = Depends(get_db)):
    """Public share-link endpoint: friends with the link can view the group cart."""
    try:
        return get_group_order_service(db, share_code)
    except GroupOrderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/{share_code}/menu")
def get_group_order_menu(share_code: str, db: Session = Depends(get_db)):
    """Public read-only menu for friends joining via a shared group link."""
    try:
        return get_group_order_menu_service(db, share_code)
    except GroupOrderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.post("/{share_code}/items")
def add_group_item(
    share_code: str,
    payload: AddGroupItemRequest,
    db: Session = Depends(get_db),
):
    """Friends with the shared link can add dishes from that restaurant."""
    try:
        return add_group_item_service(
            db,
            share_code=share_code,
            participant_name=payload.participant_name,
            dish_id=payload.dish_id,
            quantity=payload.quantity,
        )
    except GroupOrderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.patch("/{share_code}/items/{item_id}")
def update_group_item(
    share_code: str,
    item_id: int,
    payload: UpdateGroupItemRequest,
    db: Session = Depends(get_db),
):
    """Update quantity or remove a dish from an open group order."""
    try:
        return update_group_item_service(db, share_code=share_code, item_id=item_id, quantity=payload.quantity)
    except GroupOrderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.delete("/{share_code}/items/{item_id}")
def remove_group_item(share_code: str, item_id: int, db: Session = Depends(get_db)):
    """Remove a dish from an open group order."""
    try:
        return remove_group_item_service(db, share_code=share_code, item_id=item_id)
    except GroupOrderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.post("/{share_code}/import")
def import_group_order(
    share_code: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Host imports all group items into their cart for preview & explicit approval."""
    try:
        return import_group_to_cart_service(db, current_user, share_code)
    except (GroupOrderError, CartError) as exc:
        code = getattr(exc, "status_code", 400)
        raise HTTPException(status_code=code, detail=exc.message) from exc
