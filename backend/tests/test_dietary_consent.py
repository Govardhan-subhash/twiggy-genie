import asyncio
import secrets
from datetime import datetime, timedelta, timezone

import pytest

from app.models.cart import DietaryConsent
from app.models.chat import ChatSession
from app.models.restaurant import Dish, Restaurant
from app.models.user import User, UserProfile
from app.services.cart_service import CartError, add_to_cart_service
from app.services import chat_service
from app.services.order_service import place_order_service, preview_order_service


def _create_vegetarian_user(db_session, allergens=None):
    user = User(
        email=f"dietary-{secrets.token_hex(5)}@test.local",
        password_hash="test",
        is_eval=True,
    )
    user.profile = UserProfile(
        name="Dietary Consent Test",
        city="Bengaluru",
        diet="veg",
        allergens=allergens or [],
    )
    db_session.add(user)
    db_session.commit()

    session = ChatSession(
        id=f"SES-{secrets.token_hex(5).upper()}",
        user_id=user.id,
        title="Dietary consent test",
        workflow_state={},
    )
    db_session.add(session)
    db_session.commit()
    return user, session


def _issue_consent(db_session, user, session, requested_diet="nonveg", expires_at=None):
    consent = DietaryConsent(
        id=secrets.token_urlsafe(24),
        user_id=user.id,
        session_id=session.id,
        requested_diet=requested_diet,
        expires_at=expires_at or datetime.now(timezone.utc) + timedelta(minutes=30),
    )
    db_session.add(consent)
    db_session.commit()
    return consent


def _open_nonveg_dish(db_session, with_allergens=False):
    dishes = (
        db_session.query(Dish)
        .join(Restaurant)
        .filter(Restaurant.is_open.is_(True), Dish.veg_type == "nonveg")
        .all()
    )
    return next(
        dish
        for dish in dishes
        if bool(dish.allergens) is with_allergens
    )


def test_chat_consent_allows_one_cart_and_checkout_without_changing_profile(db_session):
    user, session = _create_vegetarian_user(db_session)
    dish = _open_nonveg_dish(db_session)
    consent = _issue_consent(db_session, user, session)

    cart = add_to_cart_service(
        db_session,
        user,
        dish.id,
        dietary_consent_id=consent.id,
    )

    assert cart.dietary_override == "nonveg"
    assert cart.items[0].veg_type == "nonveg"
    assert user.profile.diet == "veg"
    assert db_session.get(DietaryConsent, consent.id).consumed_at is not None

    preview = preview_order_service(db_session, user)
    assert preview.items[0].veg_type == "nonveg"

    order = place_order_service(db_session, user, preview.confirmation_id)
    assert order.items[0].veg_type == "nonveg"
    assert user.profile.diet == "veg"

    with pytest.raises(CartError, match="Dietary consent is invalid or expired"):
        add_to_cart_service(
            db_session,
            user,
            dish.id,
            dietary_consent_id=consent.id,
        )


def test_dietary_consent_does_not_bypass_allergen_guardrail(db_session):
    dish = _open_nonveg_dish(db_session, with_allergens=True)
    user, session = _create_vegetarian_user(db_session, allergens=[dish.allergens[0]])
    consent = _issue_consent(db_session, user, session)

    with pytest.raises(CartError, match="restricted allergen"):
        add_to_cart_service(
            db_session,
            user,
            dish.id,
            dietary_consent_id=consent.id,
        )

    assert db_session.get(DietaryConsent, consent.id).consumed_at is None


def test_nonveg_add_requires_current_unconsumed_consent(db_session):
    user, session = _create_vegetarian_user(db_session)
    dish = _open_nonveg_dish(db_session)

    with pytest.raises(CartError, match="preference violated"):
        add_to_cart_service(db_session, user, dish.id)

    consent = _issue_consent(
        db_session,
        user,
        session,
        expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
    )
    with pytest.raises(CartError, match="Dietary consent is invalid or expired"):
        add_to_cart_service(
            db_session,
            user,
            dish.id,
            dietary_consent_id=consent.id,
        )


def test_accepted_chat_choice_persists_private_session_bound_consent(monkeypatch, db_session):
    user, _ = _create_vegetarian_user(db_session)

    async def fake_ainvoke(_initial_state):
        return {
            "reply": "Here are non-vegetarian recommendations.",
            "tool_calls": [],
            "restaurants": [],
            "dietary_consent_requested": "nonveg",
            "pending_dietary_confirmation": None,
            "last_dishes": [],
            "last_restaurants": [],
            "pending_confirmation_id": None,
            "pending_preview": None,
            "pending_high_value": False,
            "pending_restaurant_switch": None,
            "last_order_id": None,
            "last_search_filters": {},
            "pending_location_change": False,
            "dietary_consent_id": None,
            "dietary_consent_diet": None,
            "awaiting_clarification": False,
            "pending_approval": False,
            "high_value_approval_required": False,
        }

    monkeypatch.setattr(chat_service.ordering_graph, "ainvoke", fake_ainvoke)
    response = asyncio.run(
        chat_service.handle_chat_turn(
            db_session,
            user,
            bearer_token="test-token",
            message="Yes, continue",
        )
    )

    saved_session = (
        db_session.query(ChatSession)
        .filter(ChatSession.id == response.session_id)
        .one()
    )
    consent_id = saved_session.workflow_state["dietary_consent_id"]
    consent = db_session.get(DietaryConsent, consent_id)

    assert consent.user_id == user.id
    assert consent.session_id == response.session_id
    assert consent.requested_diet == "nonveg"
    assert consent.consumed_at is None
    assert response.session_id == saved_session.id
    assert user.profile.diet == "veg"
    assert consent_id not in response.reply
