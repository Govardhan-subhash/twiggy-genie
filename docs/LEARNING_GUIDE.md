# Twiggy Genie — Learning Guide (File-by-File)

This guide explains every important file in the repository so you can understand and defend the entire system during judging.

## End-to-End Request Trace

```text
User message in browser
  → frontend/src/pages/GenieChatPage.tsx (sends POST /api/chat with Bearer JWT)
  → backend/app/api/chat.py (validates JWT via deps.py)
  → backend/app/services/chat_service.py (loads ChatSession.workflow_state from DB, saves user message)
  → backend/app/workflows/ordering_graph.py (LangGraph StateGraph)
      → understand_request → backend/app/ai/gemini_client.py (extracts Pydantic ParsedIntent)
      → route_action → search_node / cart_node / preview_node / approval_node / track_node / cancel_node
      → backend/app/ai/mcp_client.py (sends real Streamable HTTP request with Bearer JWT to /mcp)
  → backend/app/mcp/auth.py (MCPBearerAuthMiddleware verifies JWT, sets ContextVar)
  → backend/app/mcp/server.py (executes one of the exact 8 MCP tools)
  → backend/app/services/{restaurant,cart,order}_service.py + guardrails.py (authoritative checks)
  → PostgreSQL / SQLAlchemy models
  → Tool result returns through MCP client → LangGraph compose_reply → Gemini phrasing
  → chat_service.py saves assistant reply + tool_calls + workflow_state
  → React UI renders reply, collapsible MCP Tool Activity trace, live cart, and approval card
```

## File-by-File Breakdown

### `backend/app/core/config.py`
- **What it does:** Loads all environment variables via `pydantic-settings` (`Settings`).
- **Why it exists:** Centralizes URLs, secrets, tax/delivery rates, confirmation expiry, and simulator intervals with zero hardcoded secrets.
- **Key logic:** `normalized_database_url` converts `postgres://` to `postgresql+psycopg2://`.

### `backend/app/core/normalization.py`
- **What it does:** Normalizes diets (`Vegetarian` → `veg`), allergens (`peanuts` → `peanut`), and cities (`Bangalore` → `Bengaluru`).
- **Why it exists:** The dataset stores singular `"peanut"`, while evaluators may send `"peanuts"`. Normalization closes a real safety gap.
- **Judge question:** *"What if a user types 'groundnuts' or 'PEANUTS'?"* → Both normalize to `"peanut"` before matching.

### `backend/app/core/security.py`
- **What it does:** `hash_password`, `verify_password` (bcrypt 12 rounds), `create_access_token`, `decode_access_token` (PyJWT HS256).
- **Judge question:** *"Why bcrypt directly instead of passlib?"* → Fewer dependencies and no bcrypt 4/5 compatibility bugs on Python 3.12.

### `backend/app/services/guardrails.py`
- **What it does:** Authoritative Python functions for diet rules, allergen intersections, restaurant availability (including overnight hours like `18:00-02:00`), Haversine ETA, and prompt-injection detection.
- **Edge cases:** Never invents customer coordinates when `delivery_lat`/`delivery_lng` are missing; always blocks `is_open=False`.
- **Example:** `calculate_eta(12.97, 77.59, 15, None, None)` returns `(None, None, "Exact distance-based ETA requires a delivery address...")`.

### `backend/app/services/cart_service.py`
- **What it does:** Single-restaurant cart enforcement, backend bill calculation (`calculate_bill`), add/update/remove/clear.
- **Important decision:** Every mutation increments `cart.version`, automatically invalidating any previously issued `OrderConfirmation`.

### `backend/app/services/order_service.py`
- **What it does:** `preview_order_service` (issues `CNF-...` bound to user, cart version, SHA-256 snapshot hash, total, expiry) and `place_order_service` (validates everything inside a transaction, uses `FOR UPDATE` on PostgreSQL, consumes confirmation, creates order, clears cart).
- **Judge question:** *"Why hash the cart snapshot in addition to checking `cart_version`?"* → Defense-in-depth in case a dish price changes in the database between preview and placement.

### `backend/app/simulator/order_simulator.py`
- **What it does:** Pure function `compute_current_status(placed_at, stored_status, now)` advancing orders deterministically from persisted timestamps (`PLACED` → `ACCEPTED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED`).
- **Why it exists:** Survives server restarts and serverless cold starts with zero background threads or in-memory timers.

### `backend/app/mcp/auth.py` & `backend/app/mcp/server.py`
- **What they do:** Protect `/mcp` with JWT Bearer authentication, expose the exact 8 MCP tools using official `mcp 2.4.1` `MCPServer` over stateless Streamable HTTP, and delegate directly to `app/services/*`.
- **Judge question:** *"How do you know which user called `view_cart`?"* → From the verified JWT in `current_mcp_user_id` (`ContextVar`), never from a tool argument.

### `backend/app/ai/gemini_client.py` & `backend/app/workflows/ordering_graph.py`
- **What they do:** Parse user requests into Pydantic `ParsedIntent`, run a small 11-node LangGraph workflow invoking real `/mcp` tools via `app/ai/mcp_client.py`, and enforce explicit human approval via `is_explicit_order_approval()`.
- **Fallback behavior:** When `GEMINI_API_KEY` is absent or unavailable, `deterministic_intent_fallback()` keeps the workflow testable and explicitly reports `ai_provider="deterministic_fallback"`.

### `frontend/src/pages/GenieChatPage.tsx`
- **What it does:** Two-panel desktop UI (responsive on mobile): left chat panel with collapsible **MCP Tool Activity** traces and inline safe dish suggestions; right panel showing live cart, totals, ETA note, and explicit **Confirm & Place / Cancel** approval card (including >₹2,000 checkbox).

## Recommended Study Order Before Judging

1. `docs/ARCHITECTURE.md` (5 min big picture)
2. `backend/app/services/guardrails.py` (safety rules)
3. `backend/app/services/order_service.py` (confirmation snapshot & atomic placement)
4. `backend/app/mcp/auth.py` & `backend/app/mcp/server.py` (MCP + Bearer auth)
5. `backend/app/workflows/ordering_graph.py` & `backend/app/ai/gemini_client.py` (AI + approval gate)
6. `backend/app/simulator/order_simulator.py` (restart-safe tracking)
7. `frontend/src/pages/GenieChatPage.tsx` (UI flow)
8. `docs/WALKTHROUGH.md` (judge Q&A + demo script)
