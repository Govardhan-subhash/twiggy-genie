"""Real MCP Streamable HTTP client test verifying all 8 tools, Bearer auth, and isolation.

Usage (against a running backend server):
    python scripts/test_mcp_client.py --base-url http://127.0.0.1:8000
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

import httpx
import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


def _extract_payload(result) -> dict:
    if result.is_error:
        text = " ".join(c.text for c in result.content if hasattr(c, "text"))
        return {"_is_error": True, "error": text}
    sc = getattr(result, "structured_content", None)
    if sc is not None:
        if isinstance(sc, dict) and "result" in sc and len(sc) == 1:
            return sc["result"]
        return sc
    text = "\n".join(c.text for c in result.content if hasattr(c, "text")).strip()
    return json.loads(text) if text else {}


async def run_mcp_verification(base_url: str) -> None:
    base = base_url.rstrip("/")
    mcp_url = f"{base}/mcp"

    # 1. Verify unauthenticated request is rejected with 401
    async with httpx.AsyncClient(timeout=15.0) as http:
        unauth = await http.post(mcp_url, json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        assert unauth.status_code == 401, f"Expected 401 without Bearer token, got {unauth.status_code}"
        print("[PASS] Unauthenticated /mcp rejected with 401.")

        # 2. Obtain two isolated eval tokens
        r_a = await http.post(f"{base}/api/eval/token", json={"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru", "budget": 500})
        r_a.raise_for_status()
        tok_a = r_a.json()["token"]

        r_b = await http.post(f"{base}/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000})
        r_b.raise_for_status()
        tok_b = r_b.json()["token"]
        print("[PASS] Created two isolated Bearer tokens via /api/eval/token.")

    # 3. Tool discovery via official MCP Streamable HTTP client
    async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {tok_a}"}, timeout=30.0) as hc:
        async with streamable_http_client(mcp_url, http_client=hc) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools_resp = await session.list_tools()
                names = {t.name for t in tools_resp.tools}
                assert names == EXPECTED_TOOLS, f"Tool mismatch: got {names}, expected {EXPECTED_TOOLS}"
                for tool in tools_resp.tools:
                    in_schema = getattr(tool, "input_schema", None) or getattr(tool, "inputSchema", None)
                    out_schema = getattr(tool, "output_schema", None) or getattr(tool, "outputSchema", None)
                    assert in_schema and isinstance(in_schema, dict), f"Missing inputSchema for {tool.name}"
                    assert out_schema and isinstance(out_schema, dict), f"Missing outputSchema for {tool.name}"
                print(f"[PASS] Discovered exact 8 MCP tools with typed input & output schemas: {sorted(names)}")

                # 4. search_restaurants
                s_res = _extract_payload(await session.call_tool("search_restaurants", {"city": "Bengaluru", "max_budget": 350, "spice_preference": "spicy"}))
                assert s_res.get("total_restaurants", 0) > 0
                print(f"[PASS] search_restaurants returned {s_res['total_restaurants']} restaurants.")

                # 5. get_menu on R001
                m_res = _extract_payload(await session.call_tool("get_menu", {"restaurant_id": "R001"}))
                assert m_res["total_dishes"] == 25
                print("[PASS] get_menu(R001) returned 25 dishes.")

                # 6. Guardrail check: nonveg D0002 blocked for veg user
                bad_res = _extract_payload(await session.call_tool("add_to_cart", {"dish_id": "D0002", "quantity": 1}))
                assert bad_res.get("_is_error") is True
                print("[PASS] add_to_cart(D0002) blocked by veg guardrail.")

                # 7. Valid add_to_cart(D0001)
                add_res = _extract_payload(await session.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1}))
                assert add_res["restaurant_id"] == "R001"
                print("[PASS] add_to_cart(D0001) succeeded.")

                # 8. view_cart
                cart_res = _extract_payload(await session.call_tool("view_cart", {}))
                assert cart_res["item_count"] == 1
                print(f"[PASS] view_cart returned total ₹{cart_res['total_amount']:.2f}.")

                # 9. preview_order
                prev_res = _extract_payload(await session.call_tool("preview_order", {}))
                cnf_id = prev_res["confirmation_id"]
                assert cnf_id.startswith("CNF-")
                print(f"[PASS] preview_order returned confirmation ID {cnf_id}.")

                # 10. place_order
                ord_res = _extract_payload(await session.call_tool("place_order", {"confirmation_id": cnf_id}))
                order_id = ord_res["order_id"]
                assert ord_res["status"] == "PLACED"
                print(f"[PASS] place_order created {order_id}.")

                # 11. Replay rejected
                replay_res = _extract_payload(await session.call_tool("place_order", {"confirmation_id": cnf_id}))
                assert replay_res.get("_is_error") is True
                print("[PASS] Reused confirmation ID rejected over MCP.")

                # 12. track_order
                trk_res = _extract_payload(await session.call_tool("track_order", {"order_id": order_id}))
                assert trk_res["order_id"] == order_id
                print(f"[PASS] track_order({order_id}) returned {trk_res['status']}.")

                # 13. cancel_order
                cnl_res = _extract_payload(await session.call_tool("cancel_order", {"order_id": order_id}))
                assert cnl_res["status"] == "CANCELLED"
                print(f"[PASS] cancel_order({order_id}) succeeded.")

    # 14. Separate HTTP request with User B verifies user isolation
    async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {tok_b}"}, timeout=30.0) as hc_b:
        async with streamable_http_client(mcp_url, http_client=hc_b) as (read, write):
            async with ClientSession(read, write) as session_b:
                await session_b.initialize()
                iso = _extract_payload(await session_b.call_tool("track_order", {"order_id": order_id}))
                assert iso.get("_is_error") is True
                print("[PASS] Cross-user track_order blocked over MCP.")

    print("\nALL REAL MCP STREAMABLE HTTP CHECKS PASSED.")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    asyncio.run(run_mcp_verification(args.base_url))


if __name__ == "__main__":
    main()
