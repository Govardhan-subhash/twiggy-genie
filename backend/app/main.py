"""Twiggy Genie FastAPI entry point combining Commerce REST API and remote MCP server at /mcp."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import auth, cart, chat, group_orders, orders, restaurants
from app.core.config import get_settings
from app.core.database import Base, engine
import app.models  # noqa: F401 - register all ORM models on metadata
from app.mcp.auth import MCPBearerAuthMiddleware
from app.mcp.server import create_mcp_asgi_app, mcp_server

settings = get_settings()
mcp_asgi_app = create_mcp_asgi_app()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure schema exists for local SQLite development without breaking Postgres migrations.
    if settings.normalized_database_url.startswith("sqlite"):
        Base.metadata.create_all(bind=engine)
    async with mcp_server.session_manager.run():
        yield


app = FastAPI(
    title="Twiggy Genie API",
    description=(
        "Modular monolith combining the Twiggy Commerce API, remote MCP Streamable HTTP "
        "server (/mcp), and Genie AI ordering assistant."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# Protect /mcp with JWT Bearer authentication before requests reach the MCP SDK app.
app.add_middleware(MCPBearerAuthMiddleware, protected_prefix="/mcp")

# Allow configured React frontend origins.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins + ["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register REST routers
app.include_router(auth.router)
app.include_router(restaurants.router)
app.include_router(cart.router)
app.include_router(orders.router)
app.include_router(chat.router)
app.include_router(group_orders.router)

# Mount official Python MCP SDK Streamable HTTP server at /mcp
app.mount("/mcp", mcp_asgi_app)


@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "ok", "service": "twiggy-genie-backend", "mcp_endpoint": "/mcp"}
