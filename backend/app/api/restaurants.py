"""REST API endpoints for restaurant search and menu retrieval."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.restaurant import MenuResponse, SearchRestaurantsResponse
from app.services.context_suggestions import get_contextual_suggestion
from app.services.restaurant_service import (
    NotFoundError,
    get_menu_service,
    search_restaurants_service,
)

router = APIRouter(prefix="/api/restaurants", tags=["Restaurants"])


@router.get("/suggestions/context")
def get_context_suggestion(current_user: User = Depends(get_current_user)):
    """Return time-of-day (IST) and live city weather recommendation (Bonus)."""
    return get_contextual_suggestion(current_user.profile.city)


@router.get("", response_model=SearchRestaurantsResponse)
def search_restaurants(
    city: str | None = Query(default=None),
    cuisine: str | None = Query(default=None),
    diet: str | None = Query(default=None),
    jain_only: bool = Query(default=False),
    max_budget: float | None = Query(default=None, gt=0),
    max_eta: int | None = Query(default=None, gt=0),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    allergens: str | None = Query(default=None, description="Comma-separated allergens to exclude"),
    spice: str | None = Query(default=None, description="mild | medium | spicy | extra spicy"),
    q: str | None = Query(default=None, description="Keyword matching restaurant, cuisine, or dish"),
    nonveg_only: bool = Query(default=False),
    only_open: bool = Query(default=True),
    limit: int = Query(default=20, ge=1, le=120),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allergen_list = [a.strip() for a in allergens.split(",") if a.strip()] if allergens else None
    try:
        return search_restaurants_service(
            db=db,
            user=current_user,
            city=city,
            cuisine=cuisine,
            diet=diet,
            jain_only=jain_only,
            max_budget=max_budget,
            max_eta=max_eta,
            min_rating=min_rating,
            allergens=allergen_list,
            spice_preference=spice,
            query=q,
            nonveg_only=nonveg_only,
            only_open=only_open,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/{restaurant_id}", response_model=MenuResponse)
def get_restaurant_details(
    restaurant_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return get_menu_service(db, current_user, restaurant_id)
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/{restaurant_id}/menu", response_model=MenuResponse)
def get_restaurant_menu(
    restaurant_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return get_menu_service(db, current_user, restaurant_id)
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
