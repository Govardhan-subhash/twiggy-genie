"""Persistent chat session service executing the LangGraph ordering workflow."""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session, joinedload

from app.models.cart import DietaryConsent
from app.models.chat import ChatMessage, ChatSession
from app.models.user import User
from app.schemas.chat import (
    ChatMessageResponse,
    ChatReplyResponse,
    ChatSessionDetail,
    ChatSessionSummary,
    ToolTraceItem,
)
from app.services.cart_service import view_cart_service
from app.services.order_service import get_user_order_preferences
from app.workflows.ordering_graph import (
    GenieState,
    ordering_graph,
    reset_stream_event_sink,
    set_stream_event_sink,
)


def _get_or_create_session(db: Session, user: User, session_id: str | None, first_message: str) -> ChatSession:
    if session_id:
        existing = (
            db.query(ChatSession)
            .filter(ChatSession.id == session_id, ChatSession.user_id == user.id)
            .first()
        )
        if existing:
            return existing

    new_id = f"SES-{secrets.token_hex(6).upper()}"
    title = (first_message.strip()[:60] or "New Order Chat")
    session = ChatSession(
        id=new_id,
        user_id=user.id,
        title=title,
        workflow_state={},
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


async def handle_chat_turn(
    db: Session,
    user: User,
    bearer_token: str,
    message: str,
    session_id: str | None = None,
    mcp_url: str | None = None,
    event_sink=None,
) -> ChatReplyResponse:
    """Persist user message, run LangGraph workflow against live /mcp, persist state & reply."""
    session = _get_or_create_session(db, user, session_id, message)
    current_cart = view_cart_service(db, user).model_dump(mode="json")
    order_prefs = get_user_order_preferences(db, user.id)

    # Save incoming user message
    db.add(
        ChatMessage(
            session_id=session.id,
            role="user",
            content=message,
            tool_calls=[],
        )
    )
    db.commit()

    persisted = dict(session.workflow_state or {})
    initial_state: GenieState = {
        "user_message": message,
        "bearer_token": bearer_token,
        "mcp_url": mcp_url,
        "profile": {
            "user_id": user.id,
            "name": user.profile.name,
            "city": user.profile.city,
            "diet": user.profile.diet,
            "allergens": list(user.profile.allergens or []),
            "default_budget": user.profile.default_budget,
        },
        "cart": current_cart,
        "last_dishes": persisted.get("last_dishes", []),
        "last_restaurants": persisted.get("last_restaurants", []),
        "pending_confirmation_id": persisted.get("pending_confirmation_id"),
        "pending_preview": persisted.get("pending_preview"),
        "pending_high_value": persisted.get("pending_high_value", False),
        "awaiting_high_value_reconfirm": persisted.get("awaiting_high_value_reconfirm", False),
        "pending_restaurant_switch": persisted.get("pending_restaurant_switch"),
        "pending_dietary_confirmation": persisted.get("pending_dietary_confirmation"),
        "order_preferences": order_prefs,
        "last_order_id": persisted.get("last_order_id"),
        "last_search_filters": persisted.get("last_search_filters", {}),
        "pending_location_change": persisted.get("pending_location_change", False),
        "dietary_consent_id": persisted.get("dietary_consent_id"),
        "dietary_consent_diet": persisted.get("dietary_consent_diet"),
    }

    sink_token = set_stream_event_sink(event_sink)
    try:
        result_state = await ordering_graph.ainvoke(initial_state)
    finally:
        reset_stream_event_sink(sink_token)
    consent_diet = result_state.get("dietary_consent_requested")
    if consent_diet:
        now = datetime.now(timezone.utc)
        for old_consent in (
            db.query(DietaryConsent)
            .filter(
                DietaryConsent.user_id == user.id,
                DietaryConsent.session_id == session.id,
                DietaryConsent.consumed_at.is_(None),
            )
            .all()
        ):
            old_consent.consumed_at = now
        consent_id = secrets.token_urlsafe(32)
        db.add(
            DietaryConsent(
                id=consent_id,
                user_id=user.id,
                session_id=session.id,
                requested_diet=consent_diet,
                expires_at=now + timedelta(minutes=30),
            )
        )
        result_state["dietary_consent_id"] = consent_id
        result_state["dietary_consent_diet"] = consent_diet

    # Persist workflow state back to PostgreSQL so restarts don't drop context
    session.workflow_state = {
        "last_dishes": result_state.get("last_dishes", []),
        "last_restaurants": result_state.get("last_restaurants", []),
        "pending_confirmation_id": result_state.get("pending_confirmation_id"),
        "pending_preview": result_state.get("pending_preview"),
        "pending_high_value": result_state.get("pending_high_value", False),
        "awaiting_high_value_reconfirm": result_state.get("awaiting_high_value_reconfirm", False),
        "pending_restaurant_switch": result_state.get("pending_restaurant_switch"),
        "pending_dietary_confirmation": result_state.get("pending_dietary_confirmation"),
        "last_order_id": result_state.get("last_order_id"),
        "last_search_filters": result_state.get("last_search_filters", {}),
        "pending_location_change": result_state.get("pending_location_change", False),
        "dietary_consent_id": result_state.get("dietary_consent_id"),
        "dietary_consent_diet": result_state.get("dietary_consent_diet"),
    }
    session.updated_at = datetime.now(timezone.utc)

    tool_calls = result_state.get("tool_calls", [])
    reply_text = result_state.get("reply") or "I'm ready to help you order food."
    preview = result_state.get("preview") or (
        result_state.get("pending_preview") if result_state.get("pending_approval") else None
    )

    db.add(
        ChatMessage(
            session_id=session.id,
            role="assistant",
            content=reply_text,
            tool_calls=tool_calls,
            preview_data=preview,
        )
    )
    db.commit()

    latest_cart = view_cart_service(db, user).model_dump(mode="json")

    return ChatReplyResponse(
        session_id=session.id,
        reply=reply_text,
        tool_calls=[ToolTraceItem(**t) for t in tool_calls],
        cart=latest_cart,
        preview=preview,
        pending_approval=bool(result_state.get("pending_approval")),
        high_value_approval_required=bool(result_state.get("high_value_approval_required")),
        dietary_confirmation=result_state.get("dietary_confirmation"),
        restaurants=result_state.get("restaurants", []),
        order=result_state.get("order"),
        awaiting_clarification=bool(result_state.get("awaiting_clarification")),
        ai_provider=result_state.get("ai_provider", "deterministic_fallback"),
    )


def list_chat_sessions(db: Session, user: User) -> list[ChatSessionSummary]:
    sessions = (
        db.query(ChatSession)
        .filter(ChatSession.user_id == user.id)
        .order_by(ChatSession.updated_at.desc())
        .all()
    )
    return [
        ChatSessionSummary(
            id=s.id,
            title=s.title,
            created_at=s.created_at,
            updated_at=s.updated_at,
        )
        for s in sessions
    ]


def get_chat_session_detail(db: Session, user: User, session_id: str) -> ChatSessionDetail | None:
    session = (
        db.query(ChatSession)
        .options(joinedload(ChatSession.messages))
        .filter(ChatSession.id == session_id, ChatSession.user_id == user.id)
        .first()
    )
    if not session:
        return None
    return ChatSessionDetail(
        id=session.id,
        title=session.title,
        workflow_state=dict(session.workflow_state or {}),
        messages=[
            ChatMessageResponse(
                id=m.id,
                role=m.role,
                content=m.content,
                tool_calls=list(m.tool_calls or []),
                preview_data=m.preview_data,
                created_at=m.created_at,
            )
            for m in session.messages
        ],
        created_at=session.created_at,
        updated_at=session.updated_at,
    )
