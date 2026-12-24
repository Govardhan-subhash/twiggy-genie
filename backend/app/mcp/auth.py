"""Bearer token authentication middleware and context variable for the /mcp server.

Every incoming HTTP request to /mcp must carry a valid `Authorization: Bearer <jwt>`
header. The middleware validates the JWT, stores the authenticated user ID in a
request-scoped ContextVar, and rejects unauthorized requests with HTTP 401.
MCP tools read only from this ContextVar — never from tool input arguments.
"""

from contextvars import ContextVar
import jwt
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.core.security import decode_access_token

# Holds the verified integer user_id for the current async MCP request context.
current_mcp_user_id: ContextVar[int | None] = ContextVar("current_mcp_user_id", default=None)


def get_authenticated_mcp_user_id() -> int:
    """Return the authenticated user ID from the current MCP request context."""
    user_id = current_mcp_user_id.get()
    if user_id is None:
        raise PermissionError("Unauthorized MCP call: missing authenticated user context.")
    return user_id


class MCPBearerAuthMiddleware(BaseHTTPMiddleware):
    """ASGI middleware protecting /mcp with JWT Bearer authentication."""

    def __init__(self, app, protected_prefix: str = "/mcp"):
        super().__init__(app)
        self.protected_prefix = protected_prefix

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if not (path == self.protected_prefix or path.startswith(self.protected_prefix + "/")):
            return await call_next(request)

        # Allow CORS preflight requests through cleanly.
        if request.method == "OPTIONS":
            return await call_next(request)

        auth_header = request.headers.get("authorization", "")
        if not auth_header.lower().startswith("bearer "):
            return JSONResponse(
                status_code=401,
                content={"error": "Missing Bearer token. Include Authorization: Bearer <token>."},
                headers={"WWW-Authenticate": "Bearer"},
            )

        token = auth_header[7:].strip()
        if not token:
            return JSONResponse(
                status_code=401,
                content={"error": "Empty Bearer token."},
                headers={"WWW-Authenticate": "Bearer"},
            )

        try:
            payload = decode_access_token(token)
            user_id = int(payload["sub"])
        except (jwt.PyJWTError, KeyError, ValueError):
            return JSONResponse(
                status_code=401,
                content={"error": "Invalid or expired Bearer token."},
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Rewrite bare "/mcp" to "/mcp/" internally so Starlette does not emit a 307
        # Temporary Redirect on POST (some strict external MCP clients do not follow 307).
        if path == self.protected_prefix:
            request.scope["path"] = self.protected_prefix + "/"
            request.scope["raw_path"] = (self.protected_prefix + "/").encode("utf-8")

        token_handle = current_mcp_user_id.set(user_id)
        try:
            return await call_next(request)
        finally:
            current_mcp_user_id.reset(token_handle)
