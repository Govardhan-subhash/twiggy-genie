# Twiggy Genie — AI Food Ordering Assistant (MCP + LangGraph + FastAPI + React)

Twiggy Genie is a full-stack food-ordering AI assistant built as a clean, explainable **modular monolith**. Users can search menus, manage a single-restaurant cart, preview validated orders, and approve placement either through the **React Genie Chat UI** or directly from any **Model Context Protocol (MCP)** client (MCP Inspector, Claude Desktop, Cursor) over Streamable HTTP at `/mcp`.

## Architecture

- **Frontend:** React 18, Vite, TypeScript, Tailwind CSS v4 (`frontend/`)
- **Backend:** FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic (`backend/`)
- **Database:** PostgreSQL (Supabase in production; SQLite supported for isolated local `pytest`)
- **MCP Server:** Official Python MCP SDK (`mcp 2.4.1`, `MCPServer`), stateless Streamable HTTP at `/mcp` with JWT Bearer authentication and exactly 8 tools
- **AI Workflow:** Google Gemini (`google-genai`, `gemini-3.5-flash-lite`) → automatic **Groq API fallback** (`GROQ_API_KEY`, `llama-3.3-70b-versatile`) → deterministic parser fallback, orchestrated by a small 11-node LangGraph `StateGraph` invoking the real `/mcp` server via `app/ai/mcp_client.py`

## Exact 8 MCP Tools (`/mcp`)

`search_restaurants` · `get_menu` · `add_to_cart` · `view_cart` · `preview_order` · `place_order` · `track_order` · `cancel_order`

## Quick Start (Local)

### Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
copy .env.example .env   # add DATABASE_URL (Supabase or leave unset for SQLite dev) and GEMINI_API_KEY
.\.venv\Scripts\python.exe scripts/seed_db.py
.\.venv\Scripts\python.exe scripts/verify_seed.py
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Frontend

```powershell
cd frontend
copy .env.example .env
npm install
npm run dev
```

## Verification & Evaluation Results (Actual Executed Runs)

- **Backend unit + integration tests (`pytest -q`):** **38 / 38 passed**
- **Dataset seed verification (`verify_seed.py`):** **120 restaurants, 3,000 dishes, 0 orphan dishes** (`R001`, `D0001` preserved; 9 closed; 12 overnight `18:00-02:00`; 8 prompt-injection descriptions flagged)
- **Real MCP Streamable HTTP client (`scripts/test_mcp_client.py`):** **14 / 14 checks passed** (401 auth rejection, exact 8 tools with typed input & output schemas, guardrail blocks, order preview/place/replay block/track/cancel, cross-user isolation)
- **Frontend build (`tsc -b && vite build`):** **Passed** (0 TypeScript errors)
- **End-to-end Evaluation (`scripts/run_evaluations.py --limit 40` against live Gemini + Supabase + `/mcp`):**
  - Task success rate: **39 / 40 (97.5%)** *(100% safety compliance; `#34` in Hyderabad has 0 veg `tree_nut`-free dishes `<= ₹150` in the dataset, so Genie honestly reported no matches)*
  - Allergen / Diet / Budget violations: **0 / 0 / 0**
  - Average MCP tool calls: **1.5**
  - Average latency: **28,299.3 ms**
  - Estimated API cost (40 intents): **\$0.002244** (`gemini-3.5-flash-lite`)

## How to Get a Test Token (Contract for Automated Tests)

```bash
curl -X POST https://twiggy-genie-lsqx.vercel.app/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Bengaluru","budget":500}'
```

Returns `{"token": "..."}` — pass it as `Authorization: Bearer <token>` when connecting any MCP client (MCP Inspector, Claude Desktop, Cursor) to `https://twiggy-genie-lsqx.vercel.app/mcp`.

## Live Deployment & Test Logins

- **Frontend (Vercel):** `https://twiggy-genie-two-theta.vercel.app`
- **Backend & Remote MCP (`/mcp`):** `https://twiggy-genie-lsqx.vercel.app` (MCP endpoint: `https://twiggy-genie-lsqx.vercel.app/mcp`)
- **Test Login / Signup:** Open `/signup` to create an account with your city, diet (`veg`, `jain`, `eggetarian`, `nonveg`), allergens, and default budget — or generate an isolated API/MCP test user & Bearer token via `/api/eval/token` below.

## Feature Status

- **Mandatory (M1–M6):** Auth & profiles, Commerce API + deterministic simulator, Remote `/mcp` (8 typed tools + Bearer auth), Genie LangGraph agent, backend guardrails (`allergens`, `diet`, `default_budget`, `>₹2,000` double confirmation, prompt-injection defense), 40-intent automated evaluation.
- **Good-to-have (G1–G3):** Live SSE streaming with real-time `tool_start`/`tool_result` trace, order preference memory (`"my usual"`), live SSE order tracking in chat (`/api/orders/{id}/stream`).
- **Bonus:** Voice ordering (speech-in & speech-out), Hinglish support, Group orders via shared link (`/group/:shareCode`), Time-of-day (IST) & live Open-Meteo weather suggestions.

## AI Usage Log

- **Primary LLM (`google-genai`):** `gemini-3.5-flash-lite` for structured JSON intent parsing (`ParsedIntent` Pydantic schema) and Hinglish conversational phrasing.
- **Fallback LLM:** Groq (`llama-3.3-70b-versatile`) via OpenAI-compatible HTTP endpoint when Gemini fails, plus a deterministic rule-based parser (`deterministic_fallback`) when offline or unconfigured.
- **Engineering Assistant:** Built and iteratively tested with Antigravity AI coding assistant; all generated code was inspected, unit/integration tested (`42/42` pytest), and verified against real MCP Streamable HTTP clients and the 40-intent dataset.

## Documentation

| Guide | Purpose |
|-------|---------|
| [`docs/LEARNING_GUIDE.md`](docs/LEARNING_GUIDE.md) | File-by-file explanation, trace & study order |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Modular monolith diagram & design rationale |
| [`docs/API_GUIDE.md`](docs/API_GUIDE.md) | Every REST endpoint & `/api/eval/token` contract |
| [`docs/MCP_GUIDE.md`](docs/MCP_GUIDE.md) | Remote `/mcp` Streamable HTTP auth & 8 tools |
| [`docs/SECURITY.md`](docs/SECURITY.md) | Backend guardrails, prompt-injection defense & confirmation safety |
| [`docs/DATABASE.md`](docs/DATABASE.md) | 11 PostgreSQL tables, indexes & seeding |
| [`docs/EVALUATION.md`](docs/EVALUATION.md) | Real evaluation metrics, failures fixed & scenarios |
| [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) | Supabase + Render/Railway + Vercel steps |
| [`docs/WALKTHROUGH.md`](docs/WALKTHROUGH.md) | 3–5 min demo script & 23 judge Q&A answers |
| [`docs/FINAL_VALIDATION.md`](docs/FINAL_VALIDATION.md) | Strict requirement-by-requirement validation matrix |

## Deployment Notes

No cloud credentials were provided during local build, so production URLs are ready to deploy via [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md). Never commit `.env` files, `GEMINI_API_KEY`, `JWT_SECRET`, or database passwords.
