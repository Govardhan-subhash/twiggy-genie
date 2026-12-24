"""REST API endpoints for cart management."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.cart import AddToCartRequest, CartResponse, UpdateCartItemRequest
from app.services.cart_service import (
    CartError,
    add_to_cart_service,
    clear_cart_service,
    remove_from_cart_service,
    update_cart_item_service,
    view_cart_service,
)

router = APIRouter(prefix="/api/cart", tags=["Cart"])


@router.get("", response_model=CartResponse)
def view_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return view_cart_service(db, current_user)


@router.post("/items", response_model=CartResponse)
def add_to_cart(
    payload: AddToCartRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return add_to_cart_service(
            db=db,
            user=current_user,
            dish_id=payload.dish_id,
            quantity=payload.quantity,
            clear_existing_cart=payload.clear_existing_cart,
        )
    except CartError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.patch("/items/{dish_id}", response_model=CartResponse)
def update_cart_item(
    dish_id: str,
    payload: UpdateCartItemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return update_cart_item_service(db, current_user, dish_id, payload.quantity)
    except CartError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.delete("/items/{dish_id}", response_model=CartResponse)
def remove_cart_item(
    dish_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return remove_from_cart_service(db, current_user, dish_id)
    except CartError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.delete("", response_model=CartResponse)
def clear_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return clear_cart_service(db, current_user)
