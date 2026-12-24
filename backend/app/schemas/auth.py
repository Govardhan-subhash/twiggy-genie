"""Pydantic schemas for authentication, user profiles, and eval tokens."""

from pydantic import BaseModel, Field, field_validator
from app.core.normalization import normalize_allergens, normalize_city, normalize_diet


class SignupRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)
    city: str = Field(default="Bengaluru", max_length=100)
    diet: str = Field(default="veg")
    allergens: list[str] = Field(default_factory=list)
    delivery_address: str | None = Field(default=None, max_length=500)
    delivery_lat: float | None = Field(default=None, ge=-90, le=90)
    delivery_lng: float | None = Field(default=None, ge=-180, le=180)
    default_budget: float | None = Field(default=None, gt=0)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("Please provide a valid email address.")
        return cleaned

    @field_validator("diet")
    @classmethod
    def validate_diet(cls, v: str) -> str:
        return normalize_diet(v) or "veg"

    @field_validator("allergens")
    @classmethod
    def validate_allergens(cls, v: list[str]) -> list[str]:
        return normalize_allergens(v)

    @field_validator("city")
    @classmethod
    def validate_city(cls, v: str) -> str:
        return normalize_city(v) or "Bengaluru"


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class ProfileResponse(BaseModel):
    user_id: int
    email: str
    name: str
    delivery_address: str | None = None
    delivery_lat: float | None = None
    delivery_lng: float | None = None
    city: str
    diet: str
    allergens: list[str] = Field(default_factory=list)
    default_budget: float | None = None
    is_eval: bool = False


class ProfileUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    delivery_address: str | None = Field(default=None, max_length=500)
    delivery_lat: float | None = Field(default=None, ge=-90, le=90)
    delivery_lng: float | None = Field(default=None, ge=-180, le=180)
    city: str | None = Field(default=None, max_length=100)
    diet: str | None = None
    allergens: list[str] | None = None
    default_budget: float | None = Field(default=None, gt=0)

    @field_validator("diet")
    @classmethod
    def validate_diet(cls, v: str | None) -> str | None:
        return normalize_diet(v) if v is not None else None

    @field_validator("allergens")
    @classmethod
    def validate_allergens(cls, v: list[str] | None) -> list[str] | None:
        return normalize_allergens(v) if v is not None else None

    @field_validator("city")
    @classmethod
    def validate_city(cls, v: str | None) -> str | None:
        return normalize_city(v) if v is not None else None


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    profile: ProfileResponse


class EvalTokenRequest(BaseModel):
    """Exact contract required by the hackathon evaluator for POST /api/eval/token."""

    diet: str = Field(..., description="Allowed: veg, jain, eggetarian, nonveg")
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(..., min_length=1, max_length=100)
    budget: float | None = Field(default=None, gt=0)

    @field_validator("diet")
    @classmethod
    def validate_diet(cls, v: str) -> str:
        normalized = normalize_diet(v)
        if not normalized:
            raise ValueError("diet is required.")
        return normalized

    @field_validator("allergens")
    @classmethod
    def validate_allergens(cls, v: list[str]) -> list[str]:
        return normalize_allergens(v)

    @field_validator("city")
    @classmethod
    def validate_city(cls, v: str) -> str:
        return normalize_city(v) or v.strip()


class EvalTokenResponse(BaseModel):
    token: str
