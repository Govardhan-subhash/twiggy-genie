"""Tests for all Bonus features: Hinglish, time-of-day/weather suggestions, and Group Orders."""

from datetime import datetime
from unittest.mock import patch

from app.ai.gemini_client import deterministic_intent_fallback, is_explicit_order_approval
from app.services.context_suggestions import IST, get_contextual_suggestion


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_hinglish_intent_and_approval_parsing():
    """Bonus: Hinglish constraints, quantity updates, rejections, and approvals."""
    p1 = deterministic_intent_fallback("teekha veg khana 300 ke andar", {"diet": "veg"})
    assert p1.spice_preference == "spicy"
    assert p1.max_budget == 300.0
    assert p1.diet == "veg"

    p2 = deterministic_intent_fallback("2 kar do", {"cart_items": [{"dish_id": "D0001"}]})
    assert p2.action == "update_quantity"
    assert p2.quantity == 2

    p3 = deterministic_intent_fallback("kuch meetha chahiye", {})
    assert p3.cuisine == "Desserts"

    assert is_explicit_order_approval("haan order kar do") is True
    assert is_explicit_order_approval("pakka confirm") is True
    assert deterministic_intent_fallback("nahi chahiye", {"pending_confirmation_id": "CNF-1"}).action == "reject_order"


def test_time_of_day_and_weather_suggestions(client):
    """Bonus: Context suggestions endpoint returns IST meal slot and weather-aware hint."""
    tok = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
    ).json()["token"]

    with patch("app.services.context_suggestions.fetch_city_weather", return_value={"temperature_c": 22, "condition": "Rainy"}):
        res = client.get("/api/restaurants/suggestions/context", headers=_auth(tok))
        assert res.status_code == 200
        body = res.json()
        assert body["city"] == "Bengaluru"
        assert body["weather"]["condition"] == "Rainy"
        assert body["recommended_cuisine"] in {"Street Food", "Biryani"}

    morning_ist = datetime(2026, 12, 26, 8, 30, tzinfo=IST)
    ctx_morning = get_contextual_suggestion("Bengaluru", now=morning_ist)
    assert ctx_morning["meal_slot"] == "Breakfast"


def test_group_order_shared_link_flow(client):
    """Bonus: Host creates shareable group order, friend adds item, host imports to cart."""
    host_tok = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
    ).json()["token"]

    # 1. Host creates group order for R001
    created = client.post(
        "/api/group-orders",
        headers=_auth(host_tok),
        json={"restaurant_id": "R001"},
    )
    assert created.status_code == 201
    share_code = created.json()["share_code"]
    assert share_code.startswith("GRP-")

    # 2. Public menu endpoint works without auth for friends joining the shared link
    menu_res = client.get(f"/api/group-orders/{share_code}/menu")
    assert menu_res.status_code == 200
    assert len(menu_res.json()) == 25

    # 3. Friend (no auth needed with shared link) adds a veg dish D0001
    friend_add = client.post(
        f"/api/group-orders/{share_code}/items",
        json={"participant_name": "Rohan", "dish_id": "D0001", "quantity": 2},
    )
    assert friend_add.status_code == 200
    assert friend_add.json()["participants"] == ["Rohan"]
    assert friend_add.json()["total_amount"] > 0
    item_id = friend_add.json()["items"][0]["id"]

    # 3b. Friend can update quantity or remove an item before import
    patched = client.patch(f"/api/group-orders/{share_code}/items/{item_id}", json={"quantity": 1})
    assert patched.status_code == 200
    assert patched.json()["items"][0]["quantity"] == 1
    removed = client.delete(f"/api/group-orders/{share_code}/items/{item_id}")
    assert removed.status_code == 200
    assert removed.json()["items"] == []
    # Re-add for import check
    re_added = client.post(
        f"/api/group-orders/{share_code}/items",
        json={"participant_name": "Rohan", "dish_id": "D0001", "quantity": 2},
    )
    assert re_added.status_code == 200

    # 3c. Re-opening group order on the same restaurant reuses the existing OPEN share_code
    reopened = client.post(
        "/api/group-orders",
        headers=_auth(host_tok),
        json={"restaurant_id": "R001"},
    )
    assert reopened.json()["share_code"] == share_code
    assert len(reopened.json()["items"]) == 1

    # 3. Friend cannot add dish from a different restaurant
    wrong_rest = client.post(
        f"/api/group-orders/{share_code}/items",
        json={"participant_name": "Asha", "dish_id": "D0050", "quantity": 1},
    )
    assert wrong_rest.status_code == 400

    # 4. Non-host cannot import group order into their cart
    other_tok = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
    ).json()["token"]
    assert client.post(f"/api/group-orders/{share_code}/import", headers=_auth(other_tok)).status_code == 403

    # 5. Host imports group order into host cart (enforcing host guardrails)
    imported = client.post(f"/api/group-orders/{share_code}/import", headers=_auth(host_tok))
    assert imported.status_code == 200
    assert imported.json()["cart"]["item_count"] == 2
    assert imported.json()["cart"]["restaurant_id"] == "R001"
