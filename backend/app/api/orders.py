"""REST API endpoints for order preview, placement, history, tracking, and cancellation."""

import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.order import (
    CancelOrderRequest,
    CancelOrderResponse,
    OrderPreviewResponse,
    OrderResponse,
    PlaceOrderRequest,
)
from app.services.order_service import (
    OrderError,
    cancel_order_service,
    list_orders_service,
    place_order_service,
    preview_order_service,
    track_order_service,
)

router = APIRouter(prefix="/api/orders", tags=["Orders"])


@router.post("/preview", response_model=OrderPreviewResponse)
def preview_order(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return preview_order_service(db, current_user)
    except OrderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def place_order(
    payload: PlaceOrderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return place_order_service(db, current_user, payload.confirmation_id)
    except OrderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("", response_model=list[OrderResponse])
def list_orders(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_orders_service(db, current_user)


@router.get("/{order_id}", response_model=OrderResponse)
def track_order(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return track_order_service(db, current_user, order_id)
    except OrderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/{order_id}/stream")
async def stream_order_status(
    order_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Stream deterministic order status updates to the chat UI via SSE (G3)."""
    try:
        initial = track_order_service(db, current_user, order_id)
    except OrderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    async def order_events():
        last_status = None
        current = initial
        for _ in range(120):
            if await request.is_disconnected():
                break
            if current.status != last_status:
                last_status = current.status
                yield f"event: status_update\ndata: {json.dumps(current.model_dump(mode='json'), ensure_ascii=False)}\n\n"
            if current.status in {"DELIVERED", "CANCELLED"}:
                break
            await asyncio.sleep(5)
            current = track_order_service(db, current_user, order_id)

    return StreamingResponse(
        order_events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/{order_id}/cancel", response_model=CancelOrderResponse)
def cancel_order(
    order_id: str,
    payload: CancelOrderRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        reason = payload.reason if payload and payload.reason else "Cancelled by user"
        return cancel_order_service(db, current_user, order_id, reason=reason)
    except OrderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
