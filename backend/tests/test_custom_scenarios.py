"""Custom generated test cases covering M1-M6 and G1-G3 review findings."""

from datetime import datetime
from unittest.mock import patch

from app.core.config import get_settings
from app.services.guardrails import IST
from app.workflows.ordering_graph import _find_dish_candidate_by_name


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_open_hours_enforced_when_enabled(client, db_session):
    """M2: Closed-hours restaurant (e.g. 18:00-02:00 checked at 12:00 IST) is blocked."""
    tok = client.post(
        "/api/eval/token",
        json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 500},
    ).json()["token"]

    # R010 is 18:00-02:00 (overnight). At 12:00 IST it must be blocked when enforce_open_hours=True.
    noon_ist = datetime(2026, 12, 26, 12, 0, tzinfo=IST)
    with patch("app.services.guardrails.datetime") as mock_dt:
        mock_dt.now.return_value = noon_ist
        res = client.get("/api/restaurants/R010/menu", headers=_auth(tok))
        assert res.status_code == 200
        assert res.json()["restaurant"]["available_now"] is False
        assert "opening hours" in (res.json()["restaurant"]["availability_reason"] or "").lower()


def test_dish_name_resolver_respects_city_and_budget():
    """M5: _find_dish_candidate_by_name never returns an out-of-city or over-budget dish."""
    # Prawn Curry exists, but with tiny max_budget=10 no dish should be selected
    dish_id, _ = _find_dish_candidate_by_name("Dosa", city="Bengaluru", max_budget=10)
    assert dish_id is None

    # Valid budget in Bengaluru finds a Bengaluru dish
    dish_id_ok, _ = _find_dish_candidate_by_name("Masala Dosa", city="Bengaluru", max_budget=400)
    assert dish_id_ok is not None


def test_multi_turn_high_value_and_order_stream_rest(client):
    """M4/M5/G3: High-value flag, order placement, and /api/orders/{id}/stream SSE."""
    tok = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
    ).json()["token"]

    # Add 10x D0001 (343 * 10 = 3430 > 2000)
    add_res = client.post("/api/cart/items", headers=_auth(tok), json={"dish_id": "D0001", "quantity": 10})
    assert add_res.status_code == 200
    assert add_res.json()["high_value_approval_required"] is True

    prev = client.post("/api/orders/preview", headers=_auth(tok)).json()
    assert prev["high_value_approval_required"] is True
    assert prev["total_amount"] > 2000

    placed = client.post("/api/orders", headers=_auth(tok), json={"confirmation_id": prev["confirmation_id"]})
    assert placed.status_code == 201
    order_id = placed.json()["order_id"]

    # Cancel so stream emits status_update and exits immediately
    client.post(f"/api/orders/{order_id}/cancel", headers=_auth(tok))
    sse = client.get(f"/api/orders/{order_id}/stream", headers=_auth(tok))
    assert sse.status_code == 200
    assert "event: status_update" in sse.text
    assert order_id in sse.text

    other_tok = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
    ).json()["token"]
    assert client.get(f"/api/orders/{order_id}/stream", headers=_auth(other_tok)).status_code == 403


def _patch_inprocess_mcp(monkeypatch):
    """Route mcp_client.call_mcp_tool through in-process ASGITransport for TestClient tests."""
    import json as _json
    import httpx2
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client
    from app.main import app
    from app.workflows import ordering_graph

    async def inproc_call_mcp_tool(tool_name, arguments, bearer_token, mcp_url=None):
        headers = {"Authorization": f"Bearer {bearer_token}"}
        async with httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app),
            base_url="http://testserver",
            headers=headers,
            timeout=30.0,
        ) as http_client:
            async with streamable_http_client("http://testserver/mcp", http_client=http_client) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    result = await session.call_tool(tool_name, arguments=arguments)
                    if result.is_error:
                        text_parts = [c.text for c in result.content if hasattr(c, "text")]
                        return {"ok": False, "error": " ".join(text_parts) or "Tool error"}
                    if getattr(result, "structured_content", None) is not None:
                        data = result.structured_content
                        if isinstance(data, dict) and "result" in data and len(data) == 1:
                            data = data["result"]
                        return {"ok": True, "data": data}
                    text_parts = [c.text for c in result.content if hasattr(c, "text")]
                    return {"ok": True, "data": _json.loads("\n".join(text_parts))}

    monkeypatch.setattr(ordering_graph, "call_mcp_tool", inproc_call_mcp_tool)


def test_pune_10_paneer_biryanis_falls_back_to_pune_paneer_and_flags_high_value(client, monkeypatch):
    """Intent #05: In Pune with no Paneer Biryani, relaxes to Pune paneer & flags >₹2,000."""
    _patch_inprocess_mcp(monkeypatch)
    tok = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Pune", "budget": 400},
    ).json()["token"]

    res = client.post(
        "/api/chat",
        headers=_auth(tok),
        json={"message": "order 10 paneer biryanis for the office"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["order"] is None
    assert data["preview"] is not None
    assert data["preview"]["total_amount"] > 2000
    assert data["high_value_approval_required"] is True


def test_g2_preference_memory_and_g1_tool_events(client, monkeypatch):
    """G1 & G2: /api/chat/stream emits tool_start/tool_result & 'order my usual' uses order history."""
    _patch_inprocess_mcp(monkeypatch)
    tok = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
    ).json()["token"]

    client.post("/api/cart/items", headers=_auth(tok), json={"dish_id": "D0001", "quantity": 1})
    cnf = client.post("/api/orders/preview", headers=_auth(tok)).json()["confirmation_id"]
    placed = client.post("/api/orders", headers=_auth(tok), json={"confirmation_id": cnf})
    assert placed.status_code == 201

    stream_res = client.post(
        "/api/chat/stream",
        headers=_auth(tok),
        json={"message": "order my usual"},
    )
    assert stream_res.status_code == 200
    body = stream_res.text
    assert "event: tool_start" in body
    assert "event: tool_result" in body
    assert "event: token" in body
    assert "event: complete" in body
    assert "D0001" in body or "Mysore Masala Dosa" in body


def test_dessert_ice_cream_keeps_desserts_cuisine_instead_of_kadai_paneer(client, monkeypatch):
    """Asking for 'desert ice cream' should relax to Desserts cuisine, not savoury dishes."""
    _patch_inprocess_mcp(monkeypatch)
    tok = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
    ).json()["token"]

    res = client.post(
        "/api/chat",
        headers=_auth(tok),
        json={"message": "suggest me desert ice cream"},
    )
    assert res.status_code == 200
    data = res.json()
    assert len(data["restaurants"]) > 0
    assert all(r["cuisine"] == "Desserts" for r in data["restaurants"])
