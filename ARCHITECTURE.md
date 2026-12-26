# Twiggy Genie — System Architecture

Twiggy Genie is built as a **modular monolith**: a single FastAPI backend serving both the Commerce REST API and the remote MCP Streamable HTTP server at `/mcp`, sharing one service layer and one Supabase PostgreSQL database.

```text
+----------------------------------------------------------------------+
|                   React + Vite + TypeScript UI                       |
|  Login | Signup | Profile | Genie Chat | Restaurants | Cart | Orders |
|  Voice In/Out | Hinglish | Time/Weather Pill | Group Orders (/group) |
+----------------------------------+-----------------------------------+
                                   |
                        HTTPS + Bearer JWT
                                   |
+----------------------------------v-----------------------------------+
|                     FastAPI Modular Monolith                         |
|                                                                      |
|  REST Routers (/api/*)            Remote MCP Server (/mcp)           |
|  - auth.py (+ /api/eval/token)    - mcp/auth.py (Bearer middleware)  |
|  - restaurants.py (+ weather)     - mcp/server.py (8 typed tools,    |
|  - cart.py                          stateless Streamable HTTP)       |
|  - orders.py (+ SSE /stream)                                         |
|  - group_orders.py                                                   |
|  - chat.py ──> LangGraph (workflows/ordering_graph.py)               |
|                  ├─ Gemini 3.5 Flash-Lite + Groq fallback            |
|                  └─ Real MCP HTTP client (ai/mcp_client.py) ──> /mcp |
|                                                                      |
|            Shared Authoritative Service Layer (app/services/)        |
|  - auth_service.py    - guardrails.py        - restaurant_service.py |
|  - cart_service.py    - order_service.py     - chat_service.py       |
|  - group_order_service.py                    - context_suggestions.py|
|            Deterministic Simulator (simulator/order_simulator.py)    |
+----------------------------------+-----------------------------------+
                                   |
                         SQLAlchemy 2.0 + Alembic
                                   |
+----------------------------------v-----------------------------------+
|                 PostgreSQL (Supabase in production)                  |
|  users | user_profiles | restaurants | dishes | carts | cart_items   |
|  dietary_consents | orders | order_items | order_confirmations       |
|  chat_sessions | chat_messages | group_orders | group_order_items    |
+----------------------------------------------------------------------+
```

## Data Model Summary (14 Tables)

- **Identity & Preferences:** `users`, `user_profiles` (`diet`, `allergens`, `city`, `delivery_address`, `delivery_lat/lng`, `default_budget`).
- **Catalogue:** `restaurants` (120 rows, `R001`–`R120`) and `dishes` (3,000 rows, `D0001`–`D3000`, foreign-keyed to `restaurants.id`).
- **Cart & Safety:** `carts` (one per user, single restaurant, `version` counter), `cart_items` (`quantity > 0`), `dietary_consents` (short-lived session-bound override tokens).
- **Orders & Confirmations:** `order_confirmations` (unique `CNF-...` bound to `user_id`, `cart_version`, SHA-256 `snapshot_hash`, `expires_at`, `consumed_at`), `orders`, `order_items`.
- **Chat & Group Orders:** `chat_sessions` (`workflow_state` JSON), `chat_messages` (`tool_calls` JSON), `group_orders` (`share_code`), `group_order_items`.

## Key Architectural Trade-Offs

1. **Modular monolith over microservices:** Zero inter-service network hops; REST and `/mcp` share the exact same `app/services/` guardrail and pricing functions so safety rules can never diverge.
2. **PostgreSQL over MongoDB / vector DBs:** The dataset is structured relational data requiring strict foreign keys, numeric range filters (price, spice, rating, ETA), and atomic row-locked transactions (`SELECT ... FOR UPDATE`).
3. **Stateless `/mcp` (`stateless_http=True`):** Eliminates in-memory MCP session affinity so independent HTTP requests survive restarts and work cleanly behind load balancers or serverless hosts.
4. **AI separated from authority:** Gemini handles natural-language intent parsing and Hinglish phrasing; backend Python code and PostgreSQL remain authoritative for prices, totals, allergen/diet blocks, availability, confirmation validity, and order status.
5. **Deterministic timestamp-based order simulator:** Advances `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` purely from `placed_at` in PostgreSQL with no background threads or in-memory timers.

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) and [`docs/DATABASE.md`](docs/DATABASE.md) for deeper details.
