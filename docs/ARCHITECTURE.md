# Twiggy Genie — System Architecture

Twiggy Genie is built as a **modular monolith**: a single FastAPI backend serving both the Commerce REST API and the remote MCP Streamable HTTP server at `/mcp`, sharing one service layer and one relational database.

```text
+----------------------------------------------------------------------+
|                   React + Vite + TypeScript UI                       |
|  Login | Signup | Profile | Genie Chat | Restaurants | Cart | Orders |
+----------------------------------+-----------------------------------+
                                   |
                        HTTPS + Bearer JWT
                                   |
+----------------------------------v-----------------------------------+
|                     FastAPI Modular Monolith                         |
|                                                                      |
|  REST Routers (/api/*)            Remote MCP Server (/mcp)           |
|  - auth.py (+ /api/eval/token)    - mcp/auth.py (Bearer middleware)  |
|  - restaurants.py                 - mcp/server.py (8 exact tools,    |
|  - cart.py                          stateless Streamable HTTP)       |
|  - orders.py                                                         |
|  - chat.py ──> LangGraph (workflows/ordering_graph.py)               |
|                  ├─ Gemini client (ai/gemini_client.py)              |
|                  └─ Real MCP HTTP client (ai/mcp_client.py) ──> /mcp |
|                                                                      |
|            Shared Authoritative Service Layer (app/services/)        |
|  - auth_service.py    - guardrails.py        - restaurant_service.py |
|  - cart_service.py    - order_service.py     - chat_service.py       |
|            Deterministic Simulator (simulator/order_simulator.py)    |
+----------------------------------+-----------------------------------+
                                   |
                         SQLAlchemy 2.0 + Alembic
                                   |
+----------------------------------v-----------------------------------+
|                 PostgreSQL (Supabase in production)                  |
|  users | user_profiles | restaurants | dishes | carts | cart_items   |
|  orders | order_items | order_confirmations | chat_sessions/messages |
+----------------------------------------------------------------------+
```

## Why This Architecture?

1. **Modular monolith over microservices:** Fast to build, simple to debug, zero inter-service network overhead, and easy for a student team to explain end-to-end.
2. **PostgreSQL over MongoDB / vector DBs:** The supplied dataset (120 restaurants, 3,000 dishes) is structured relational data with strict foreign keys, numeric range filters (price, spice, rating, ETA), and atomic order transactions. No vector database is needed.
3. **Single service layer for REST and MCP:** Both `/api/*` and `/mcp` call the exact same functions in `app/services/`, eliminating duplicate business rules or diverging safety logic.
4. **AI separated from authority:** Gemini handles natural-language understanding and conversational phrasing. Backend Python code and PostgreSQL enforce prices, totals, diet/allergen rules, availability, confirmations, ownership, and order lifecycle status.
5. **Stateless `/mcp` (`stateless_http=True`):** Every MCP HTTP request authenticates via Bearer JWT and executes against PostgreSQL with zero in-memory session state, enabling horizontal scaling and surviving restarts.

## Recommendation Fallbacks and Dietary Confirmation

- Restaurant search first applies every requested filter. If no result matches a requested cuisine, the workflow retries once without only that cuisine filter; budget, diet, allergens, spice, availability, and other constraints remain in force. The response clearly labels the results as alternatives.
- If an explicit request is less restrictive than the user's saved diet, the chat stores a pending confirmation and shows **Yes, continue** / **No, keep saved preference** actions. Either choice searches the original budget and other filters. An accepted choice creates a short-lived, single-use authorization for the requested dish to enter the cart; it does not edit the profile, bypass allergen restrictions, or approve order placement.
- The accepted diet applies only to that explicit request and its cart flow. A later generic search defaults to the saved profile diet; model-inferred diet values and an earlier consent are not search defaults.
- A budget-only follow-up updates the budget on the prior search while preserving its city, diet, dish/cuisine, spice, allergen, and other filters.
- When an exact dish query has no results, the workflow may broaden that query while preserving hard constraints. Meat-specific requests retain a non-vegetarian-only filter so broadening does not substitute vegetarian dishes.
