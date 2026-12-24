"""End-to-end REST API integration tests verifying auth, guardrails, confirmations, and isolation."""

from datetime import datetime, timedelta, timezone

from app.models.order import OrderConfirmation
from app.models.restaurant import Dish, Restaurant


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_signup_login_and_profile_persistence(client):
    res = client.post(
        "/api/auth/signup",
        json={
            "name": "Priya Nair",
            "email": "priya@test.local",
            "password": "StrongPassword123",
            "city": "Bengaluru",
            "diet": "veg",
            "allergens": ["peanuts"],
            "default_budget": 350,
        },
    )
    assert res.status_code == 201
    data = res.json()
    token = data["access_token"]
    assert data["profile"]["allergens"] == ["peanut"]

    # Login works
    login_res = client.post(
        "/api/auth/login",
        json={"email": "priya@test.local", "password": "StrongPassword123"},
    )
    assert login_res.status_code == 200

    # Wrong password rejected
    bad_res = client.post(
        "/api/auth/login",
        json={"email": "priya@test.local", "password": "wrong"},
    )
    assert bad_res.status_code == 401

    # Profile update persists
    upd = client.put(
        "/api/profile",
        headers=_auth_headers(token),
        json={"delivery_address": "MG Road, Bengaluru", "delivery_lat": 12.9716, "delivery_lng": 77.5946},
    )
    assert upd.status_code == 200
    assert upd.json()["delivery_lat"] == 12.9716


def test_eval_token_endpoint_contract(client):
    res = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru", "budget": 500},
    )
    assert res.status_code == 200
    body = res.json()
    assert list(body.keys()) == ["token"]
    assert len(body["token"]) > 20

    # Token authenticates profile request
    prof = client.get("/api/profile", headers=_auth_headers(body["token"]))
    assert prof.status_code == 200
    assert prof.json()["diet"] == "veg"
    assert prof.json()["allergens"] == ["peanut"]


def test_full_commerce_confirmation_and_security_flow(client, db_session):
    # Create User A (veg, peanut-allergic) and User B (nonveg)
    tok_a = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru", "budget": 500},
    ).json()["token"]
    tok_b = client.post(
        "/api/eval/token",
        json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000},
    ).json()["token"]

    # 1. Veg user blocked from adding non-veg dish D0002 (Chettinad Chicken)
    blocked_diet = client.post("/api/cart/items", headers=_auth_headers(tok_a), json={"dish_id": "D0002", "quantity": 1})
    assert blocked_diet.status_code == 400
    assert "vegetarian" in blocked_diet.json()["detail"].lower()

    # 2. Peanut-allergic user blocked from adding peanut dish
    peanut_dish = (
        db_session.query(Dish)
        .join(Restaurant)
        .filter(Restaurant.is_open.is_(True), Dish.veg_type == "veg")
        .all()
    )
    p_dish = next(d for d in peanut_dish if "peanut" in (d.allergens or []))
    blocked_allergen = client.post("/api/cart/items", headers=_auth_headers(tok_a), json={"dish_id": p_dish.id, "quantity": 1})
    assert blocked_allergen.status_code == 400
    assert "peanut" in blocked_allergen.json()["detail"].lower()

    # 3. Closed restaurant R013 blocked
    closed_dish = db_session.query(Dish).filter(Dish.restaurant_id == "R013").first()
    blocked_closed = client.post("/api/cart/items", headers=_auth_headers(tok_a), json={"dish_id": closed_dish.id, "quantity": 1})
    assert blocked_closed.status_code == 400
    assert "closed" in blocked_closed.json()["detail"].lower()

    # 4. Safe veg dish D0001 (Mysore Masala Dosa from R001) succeeds
    add_ok = client.post("/api/cart/items", headers=_auth_headers(tok_a), json={"dish_id": "D0001", "quantity": 1})
    assert add_ok.status_code == 200
    assert add_ok.json()["restaurant_id"] == "R001"

    # 5. Cross-restaurant dish triggers conflict without clearing existing cart
    other_dish = (
        db_session.query(Dish)
        .join(Restaurant)
        .filter(Restaurant.is_open.is_(True), Restaurant.id != "R001", Dish.veg_type == "veg")
        .all()
    )
    safe_other = next(d for d in other_dish if "peanut" not in (d.allergens or []))
    conflict = client.post("/api/cart/items", headers=_auth_headers(tok_a), json={"dish_id": safe_other.id, "quantity": 1})
    assert conflict.status_code == 200
    assert conflict.json()["restaurant_conflict"] is True
    assert conflict.json()["restaurant_id"] == "R001"

    # 6. Preview creates confirmation ID
    prev1 = client.post("/api/orders/preview", headers=_auth_headers(tok_a))
    assert prev1.status_code == 200
    cnf1 = prev1.json()["confirmation_id"]

    # 7. User B CANNOT use User A's confirmation ID
    cross_user = client.post("/api/orders", headers=_auth_headers(tok_b), json={"confirmation_id": cnf1})
    assert cross_user.status_code == 403

    # 8. Modifying cart invalidates confirmation ID cnf1
    client.patch("/api/cart/items/D0001", headers=_auth_headers(tok_a), json={"quantity": 2})
    stale = client.post("/api/orders", headers=_auth_headers(tok_a), json={"confirmation_id": cnf1})
    assert stale.status_code == 409

    # 9. Expired confirmation rejected
    prev2 = client.post("/api/orders/preview", headers=_auth_headers(tok_a)).json()
    cnf2 = prev2["confirmation_id"]
    rec = db_session.get(OrderConfirmation, cnf2)
    rec.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()
    expired = client.post("/api/orders", headers=_auth_headers(tok_a), json={"confirmation_id": cnf2})
    assert expired.status_code == 400

    # 10. Valid preview + placement succeeds atomically
    prev3 = client.post("/api/orders/preview", headers=_auth_headers(tok_a)).json()
    cnf3 = prev3["confirmation_id"]
    placed = client.post("/api/orders", headers=_auth_headers(tok_a), json={"confirmation_id": cnf3})
    assert placed.status_code == 201
    order_id = placed.json()["order_id"]

    # 11. Reusing confirmation ID fails
    reused = client.post("/api/orders", headers=_auth_headers(tok_a), json={"confirmation_id": cnf3})
    assert reused.status_code == 409

    # 12. User B CANNOT track or cancel User A's order
    assert client.get(f"/api/orders/{order_id}", headers=_auth_headers(tok_b)).status_code == 403
    assert client.post(f"/api/orders/{order_id}/cancel", headers=_auth_headers(tok_b)).status_code == 403

    # 13. User A tracks and cancels order
    tracked = client.get(f"/api/orders/{order_id}", headers=_auth_headers(tok_a))
    assert tracked.status_code == 200
    assert tracked.json()["status"] == "PLACED"

    cancelled = client.post(f"/api/orders/{order_id}/cancel", headers=_auth_headers(tok_a))
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"
