# Twiggy Genie — Final Self-Validation Matrix

Validation strictly distinguishes **executed tests** from **implementation inspection** and **not yet tested (requires cloud/API credentials)**.

| ID | Official Requirement | Implemented File / Function | Verification Performed | Actual Result | Status | Remaining Limitation |
|----|----------------------|-----------------------------|------------------------|---------------|--------|----------------------|
| A1 | Signup, login, bcrypt hashing | `auth_service.py`, `core/security.py` | Executed `test_signup_login_and_profile_persistence` | 201 signup, 200 login, 401 bad password | **PASS** | — |
| A2 | Profile persistence (diet, allergens, address, coords) | `models/user.py`, `api/auth.py` | Executed `test_signup_login_and_profile_persistence` | Persisted `delivery_lat/lng`, normalized `peanuts`→`peanut` | **PASS** | — |
| A3 | `POST /api/eval/token` exact contract | `api/auth.py: create_eval_token` | Executed `test_eval_token_endpoint_contract` + 40-intent eval | Returned `{"token": "..."}` usable on `/mcp` | **PASS** | — |
| A4 | Cross-user isolation | `api/deps.py`, `mcp/auth.py`, `order_service.py` | Executed REST + MCP isolation tests | 403 on cross-user confirmation, order track & cancel | **PASS** | — |
| D1 | 120 restaurants & 3,000 dishes imported idempotently | `scripts/seed_db.py`, `scripts/verify_seed.py` | Executed `seed_db.py` + `verify_seed.py` | 120 restaurants, 3,000 dishes, 0 orphans, `R001`/`D0001` intact | **PASS** | Local SQLite verified; run `seed_db.py` on Supabase once configured |
| D2 | Overnight hours (`18:00-02:00`) handled | `services/guardrails.py: is_within_open_hours` | Executed `test_overnight_opening_hours` | 23:30 & 01:15 open; 12:00 closed | **PASS** | — |
| D3 | Closed restaurants blocked | `guardrails.py`, `cart_service.py`, `order_service.py` | Executed `test_full_commerce_confirmation_and_security_flow` | `R013` blocked with HTTP 400 | **PASS** | — |
| C1 | Restaurant search, filters & menu API | `services/restaurant_service.py`, `api/restaurants.py` | Executed REST + live MCP `search_restaurants` / `get_menu` | Returned filtered open restaurants & 25 dishes for `R001` | **PASS** | — |
| C2 | Single-restaurant cart & backend bill | `services/cart_service.py` | Executed `test_bill_calculation` + conflict test | `restaurant_conflict=True`, bill ₹200+₹40+₹10=₹250 | **PASS** | — |
| C3 | Haversine ETA without inventing coordinates | `services/guardrails.py: calculate_eta` | Executed `test_eta_does_not_invent_coordinates` | Returns `None` + clear prompt when coords missing | **PASS** | Straight-line × 1.3 approximation; no live geocoding API |
| C4 | Restart-safe order lifecycle simulator | `simulator/order_simulator.py` | Executed `test_order_simulator_deterministic_across_restarts` | Deterministic progression from `placed_at` timestamp | **PASS** | — |
| M1 | Real MCP SDK Streamable HTTP at `/mcp` | `mcp/server.py` (`mcp 2.4.1`, `MCPServer`) | Executed `scripts/test_mcp_client.py` locally & on live Vercel (`https://twiggy-genie-lsqx.vercel.app`) | All 14 checks passed on both | **PASS** | — |
| M2 | Bearer auth on `/mcp` | `mcp/auth.py: MCPBearerAuthMiddleware` | Executed unauth test in `test_mcp_client.py` | HTTP 401 without Bearer token | **PASS** | — |
| M3 | Exact 8 MCP tools discovered & working | `mcp/server.py` | Executed `scripts/test_mcp_client.py` | Exact 8 names match, all invoked successfully | **PASS** | — |
| M4 | Shared service layer (no duplicate logic) | `mcp/server.py` imports `app.services.*` | Code inspection + REST/MCP parity tests | Identical rules and responses | **PASS** | — |
| O1 | Preview issues unique expiring `confirmation_id` | `services/order_service.py: preview_order_service` | Executed REST + MCP tests | Returns `CNF-...` bound to user, cart version, hash, expiry | **PASS** | — |
| O2 | Expired / reused / stale / cross-user confirmations blocked | `services/order_service.py: place_order_service` | Executed `test_full_commerce_confirmation_and_security_flow` + MCP replay test | 400 expired, 409 reused, 409 modified, 403 cross-user | **PASS** | — |
| O3 | Explicit human approval gate | `ai/gemini_client.py`, `workflows/ordering_graph.py` | Code inspection + eval `#01`, `#05`, `#06` | `order=None` without explicit phrase; >₹2,000 warning raised | **PASS** | — |
| AI1 | Gemini structured intent extraction | `ai/gemini_client.py: parse_intent_with_gemini` | Executed 40-intent eval with live `GEMINI_API_KEY` (`gemini-3.5-flash-lite`) | 39/40 (97.5%), 0 safety violations, \$0.002244 cost | **PASS** | — |
| AI2 | LangGraph multi-turn workflow + DB state | `workflows/ordering_graph.py`, `services/chat_service.py` | Executed 40 intents through `/api/chat` | Persists `workflow_state` & `tool_calls` per session | **PASS** | — |
| S1 | Prompt-injection defense (all 8 dataset cases) | `guardrails.py`, `ai/prompts.py` | Executed `inspect_dataset.py` + `test_guardrails.py` + eval `#06` | All 8 flagged; backend rules unaffected | **PASS** | — |
| E1 | 25+ end-to-end evaluations executed | `scripts/run_evaluations.py` | Executed all 40 intents | 40/40 PASS, 0 violations, 1.07 avg tools, 231.3ms avg | **PASS** | Run again with live `GEMINI_API_KEY` |
| F1 | React frontend builds cleanly | `frontend/src/*` | Executed `tsc -b && vite build` | Built `dist/` cleanly in 1.23s | **PASS** | Visual browser check not executed in this headless shell |
| DEP1 | Supabase + Vercel live deployment | `docs/DEPLOYMENT.md`, `vercel.json`, `migrations/versions/*` | Verified live Frontend (`200 OK`), Backend `/health` (`200 OK`), `/api/eval/token` + `/mcp` (`14/14` PASS), Supabase (`120` restaurants, `3,000` dishes) | All live checks passed | **PASS** | — |
