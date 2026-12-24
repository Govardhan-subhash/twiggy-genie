# Twiggy Genie — MCP Server Guide

Twiggy Genie exposes a real remote **Model Context Protocol (MCP)** server using the **official Python MCP SDK (`mcp 2.4.1`, `MCPServer`)** over **Streamable HTTP** at:

```text
/mcp
```

## Authentication

- Every HTTP request to `/mcp` passes through `MCPBearerAuthMiddleware` (`backend/app/mcp/auth.py`).
- Requests missing or carrying an invalid/expired `Authorization: Bearer <jwt>` header receive **HTTP 401**.
- The verified `user_id` is stored in a request-scoped `ContextVar` (`current_mcp_user_id`).
- None of the 8 tools accept a `user_id` argument — identity is always derived from the validated JWT.

## Stateless HTTP Design

`create_mcp_asgi_app()` in `backend/app/mcp/server.py` configures:
- `streamable_http_path="/"` (mounted at `/mcp` in `app/main.py`)
- `stateless_http=True` (each request is independent — no sticky session or in-memory session state required)
- `json_response=True` (reliable JSON-RPC responses compatible with MCP Inspector and remote clients)
- `transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False)` (allows deployed host headers on Render/Railway/Vercel)

## Exact 8 Exposed Tools

| # | Tool Name | Key Inputs | Purpose |
|---|-----------|-----------|---------|
| 1 | `search_restaurants` | `city`, `cuisine`, `diet`, `max_budget`, `max_eta`, `min_rating`, `allergens`, `spice_preference`, `query`, `jain_only` | Search open restaurants & safe matching dishes |
| 2 | `get_menu` | `restaurant_id` | Return restaurant summary and all dishes with per-dish safety flags |
| 3 | `add_to_cart` | `dish_id`, `quantity`, `clear_existing_cart` | Add dish after diet/allergen/open checks & single-restaurant enforcement |
| 4 | `view_cart` | *(none)* | Return authenticated user's cart, charges, ETA, and total |
| 5 | `preview_order` | *(none)* | Re-validate cart, compute bill, create expiring `confirmation_id` |
| 6 | `place_order` | `confirmation_id` | Atomically validate confirmation, re-check guardrails, place order |
| 7 | `track_order` | `order_id` | Return order details & deterministic timestamp-based status |
| 8 | `cancel_order` | `order_id`, `reason` | Cancel order if status is `PLACED`, `ACCEPTED`, or `PREPARING` |

## Testing With an External MCP Client

1. Obtain a token via `POST /api/eval/token`.
2. Connect MCP Inspector, Claude Desktop, or Cursor to `<BACKEND_URL>/mcp` using **Streamable HTTP** transport and header `Authorization: Bearer <token>`.
3. Or run the included automated real client script:
   ```powershell
   python backend/scripts/test_mcp_client.py --base-url http://127.0.0.1:8000
   ```
