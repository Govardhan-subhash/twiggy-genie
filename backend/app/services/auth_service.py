"""Authentication, user profile, and evaluation token services."""

import secrets
from sqlalchemy.orm import Session

from app.core.normalization import normalize_allergens, normalize_city, normalize_diet
from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User, UserProfile
from app.schemas.auth import (
    AuthResponse,
    EvalTokenRequest,
    ProfileResponse,
    ProfileUpdateRequest,
    SignupRequest,
)


class AuthError(Exception):
    """Domain error for authentication failures."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def build_profile_response(user: User) -> ProfileResponse:
    profile = user.profile
    return ProfileResponse(
        user_id=user.id,
        email=user.email,
        name=profile.name,
        delivery_address=profile.delivery_address,
        delivery_lat=profile.delivery_lat,
        delivery_lng=profile.delivery_lng,
        city=profile.city,
        diet=profile.diet,
        allergens=list(profile.allergens or []),
        default_budget=profile.default_budget,
        is_eval=user.is_eval,
    )


def signup_user(db: Session, payload: SignupRequest) -> AuthResponse:
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing:
        raise AuthError("An account with this email already exists.", status_code=409)

    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        is_eval=False,
    )
    db.add(user)
    db.flush()

    profile = UserProfile(
        user_id=user.id,
        name=payload.name.strip(),
        delivery_address=payload.delivery_address,
        delivery_lat=payload.delivery_lat,
        delivery_lng=payload.delivery_lng,
        city=normalize_city(payload.city) or "Bengaluru",
        diet=normalize_diet(payload.diet) or "veg",
        allergens=normalize_allergens(payload.allergens),
        default_budget=payload.default_budget,
    )
    db.add(profile)
    db.commit()
    db.refresh(user)

    token = create_access_token(user_id=user.id, email=user.email, is_eval=False)
    return AuthResponse(access_token=token, profile=build_profile_response(user))


def login_user(db: Session, email: str, password: str) -> AuthResponse:
    user = db.query(User).filter(User.email == email.strip().lower()).first()
    if not user or not verify_password(password, user.password_hash):
        raise AuthError("Invalid email or password.", status_code=401)
    if not user.profile:
        # Defensive auto-heal if a user row was ever created without a profile
        profile = UserProfile(user_id=user.id, name=user.email.split("@")[0], city="Bengaluru", diet="veg", allergens=[])
        db.add(profile)
        db.commit()
        db.refresh(user)

    token = create_access_token(user_id=user.id, email=user.email, is_eval=user.is_eval)
    return AuthResponse(access_token=token, profile=build_profile_response(user))


def update_user_profile(db: Session, user: User, payload: ProfileUpdateRequest) -> ProfileResponse:
    profile = user.profile
    if payload.name is not None:
        profile.name = payload.name.strip()
    if payload.delivery_address is not None:
        profile.delivery_address = payload.delivery_address.strip() or None
    if payload.delivery_lat is not None:
        profile.delivery_lat = payload.delivery_lat
    if payload.delivery_lng is not None:
        profile.delivery_lng = payload.delivery_lng
    if payload.city is not None:
        profile.city = payload.city
    if payload.diet is not None:
        profile.diet = payload.diet
    if payload.allergens is not None:
        profile.allergens = payload.allergens
    if payload.default_budget is not None:
        profile.default_budget = payload.default_budget

    db.commit()
    db.refresh(user)
    return build_profile_response(user)


def create_eval_user_and_token(db: Session, payload: EvalTokenRequest) -> str:
    """Create an isolated evaluation user + profile and return a Bearer JWT."""
    random_suffix = secrets.token_hex(8)
    eval_email = f"eval-{random_suffix}@twiggy-genie.local"
    random_password = secrets.token_urlsafe(24)

    user = User(
        email=eval_email,
        password_hash=hash_password(random_password),
        is_eval=True,
    )
    db.add(user)
    db.flush()

    profile = UserProfile(
        user_id=user.id,
        name=f"Eval User {random_suffix[:6]}",
        city=payload.city,
        diet=payload.diet,
        allergens=payload.allergens,
        default_budget=payload.budget,
        # Intentionally leave delivery_lat/lng None — never invent coordinates.
        delivery_address=None,
        delivery_lat=None,
        delivery_lng=None,
    )
    db.add(profile)
    db.commit()
    db.refresh(user)

    return create_access_token(user_id=user.id, email=user.email, is_eval=True)
