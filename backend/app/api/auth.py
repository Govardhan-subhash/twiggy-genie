"""Authentication, profile, and required /api/eval/token endpoints."""

import logging
import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.models.user import User
from app.schemas.auth import (
    AuthResponse,
    EvalTokenRequest,
    EvalTokenResponse,
    LoginRequest,
    ProfileResponse,
    ProfileUpdateRequest,
    SignupRequest,
)
from app.services.auth_service import (
    AuthError,
    build_profile_response,
    create_eval_user_and_token,
    login_user,
    signup_user,
    update_user_profile,
)

router = APIRouter(tags=["Auth & Profile"])
logger = logging.getLogger(__name__)

# Simple per-process sliding window rate limiter for /api/eval/token
_eval_requests: dict[str, deque[float]] = defaultdict(deque)


def _enforce_eval_rate_limit(client_ip: str) -> None:
    settings = get_settings()
    limit = settings.eval_token_rate_limit_per_minute
    now = time.monotonic()
    bucket = _eval_requests[client_ip]
    while bucket and now - bucket[0] > 60.0:
        bucket.popleft()
    if len(bucket) >= limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded for evaluation token requests.",
        )
    bucket.append(now)


@router.post("/api/auth/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, db: Session = Depends(get_db)):
    try:
        return signup_user(db, payload)
    except AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except SQLAlchemyError as exc:
        logger.exception("Database error during signup")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database temporarily unavailable. Please try again.",
        ) from exc


@router.post("/api/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    try:
        return login_user(db, payload.email, payload.password)
    except AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except SQLAlchemyError as exc:
        logger.exception("Database error during login")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database temporarily unavailable. Please try again.",
        ) from exc


@router.get("/api/profile", response_model=ProfileResponse)
def get_profile(current_user: User = Depends(get_current_user)):
    return build_profile_response(current_user)


@router.put("/api/profile", response_model=ProfileResponse)
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return update_user_profile(db, current_user, payload)


@router.post("/api/eval/token", response_model=EvalTokenResponse)
def create_eval_token(
    payload: EvalTokenRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Create a fresh evaluation user + profile and return a JWT usable for /mcp Bearer auth."""
    settings = get_settings()
    if not settings.enable_eval_token_endpoint:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Evaluation token endpoint is disabled.",
        )
    client_ip = request.client.host if request.client else "unknown"
    _enforce_eval_rate_limit(client_ip)
    token = create_eval_user_and_token(db, payload)
    return EvalTokenResponse(token=token)
