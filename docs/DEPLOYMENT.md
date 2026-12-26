# Twiggy Genie — Deployment Guide (Supabase + Render/Railway + Vercel)

## Recommended Production Topology

| Component | Platform | Live URL / Status |
|-----------|----------|-------------------|
| Database | **Supabase PostgreSQL** | `db.gmnqadmesqekjecpariv.supabase.co` (migrated `0001`–`0003`, 120 restaurants, 3,000 dishes) |
| Backend + Remote MCP (`/mcp`) | **Vercel** (`backend/vercel.json`) | `https://twiggy-genie-lsqx.vercel.app` (`14/14` live MCP checks passed) |
| Frontend | **Vercel** (`frontend/vercel.json`) | `https://twiggy-genie-two-theta.vercel.app` (`200 OK`) |

## Step 1: Supabase PostgreSQL

1. Create a Supabase project and copy the PostgreSQL pooler URI from **Project Settings → Database**.
2. Set `DATABASE_URL` in `backend/.env` (or host env vars):
   ```env
   DATABASE_URL=postgresql+psycopg2://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres
   ```
3. Run schema creation / Alembic migration once (never on every request):
   ```powershell
   cd backend
   alembic upgrade head
   python scripts/seed_db.py
   python scripts/verify_seed.py
   ```
   Existing databases must also apply the `0002_dietary_cart_consent` migration before deploying this version.

## Step 2: Backend & MCP Server

Configure these environment variables on Render/Railway (never commit real values):

```env
DATABASE_URL=<supabase-pooler-url>
GEMINI_API_KEY=<your-google-gemini-api-key>
GEMINI_MODEL=gemini-3.5-flash-lite
GROQ_API_KEY=<optional-groq-fallback-api-key>
GROQ_MODEL=llama-3.3-70b-versatile
JWT_SECRET=<long-random-secret>
FRONTEND_ORIGIN=https://<your-vercel-app>.vercel.app
MCP_SERVER_URL=https://<your-backend-url>/mcp
ENABLE_EVAL_TOKEN_ENDPOINT=true
```

Start command:
```bash
uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

### Day-2 Verification Gate

After deploying, immediately test the **live** `/mcp` URL using an external MCP client:
```powershell
python backend/scripts/test_mcp_client.py --base-url https://<your-backend-url>
```

## Step 3: React Frontend on Vercel

1. Import the repository into Vercel and set **Root Directory** to `frontend`.
2. Add environment variable:
   ```env
   VITE_API_BASE_URL=https://<your-backend-url>
   ```
3. Deploy. Never place `GEMINI_API_KEY`, `JWT_SECRET`, or `DATABASE_URL` in `VITE_*` variables.

## Why Vercel Works for Both Frontend & Backend + MCP

Our `/mcp` server uses `stateless_http=True` (`app/mcp/server.py`) with `NullPool` on Supabase (`app/core/database.py`) and zero in-memory session state, so it works cleanly on Vercel Serverless (`https://twiggy-genie-lsqx.vercel.app/mcp`, verified with all 14 real MCP Streamable HTTP checks). If you ever need persistent long-lived SSE connections beyond serverless timeouts, the same FastAPI app can also run on Render or Railway without code changes.
