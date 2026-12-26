"""Application settings loaded from environment variables."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for Twiggy Genie backend.

    Values are read from environment variables or backend/.env.
    No secrets are hardcoded here.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    database_url: str = "sqlite:///./twiggy_genie_dev.db"

    # Gemini AI (primary) & Groq AI (fallback)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_timeout_seconds: float = 20.0
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_timeout_seconds: float = 20.0

    # JWT Authentication
    jwt_secret: str = "dev-only-insecure-secret-change-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440  # 24 hours

    # Frontend CORS
    frontend_origin: str = "http://localhost:5173"

    # MCP server URL called by Genie's MCP client
    mcp_server_url: str = "http://127.0.0.1:8000/mcp"

    # Evaluation token endpoint (enabled by default for hackathon judging)
    enable_eval_token_endpoint: bool = True
    eval_token_rate_limit_per_minute: int = 120

    # Order safety rules
    confirmation_expiry_minutes: int = 10
    high_value_approval_threshold_inr: float = 2000.0
    enforce_open_hours: bool = True

    # Delivery & pricing rules
    delivery_fee_inr: float = 40.0
    tax_rate_percent: float = 5.0
    average_travel_speed_kmh: float = 25.0
    handoff_buffer_minutes: int = 5

    # Deterministic order simulator intervals (seconds elapsed since placement)
    simulator_accepted_seconds: int = 30
    simulator_preparing_seconds: int = 90
    simulator_out_for_delivery_seconds: int = 210
    simulator_delivered_seconds: int = 360

    @property
    def normalized_database_url(self) -> str:
        """Ensure postgres:// URLs from hosting providers use psycopg2."""
        url = self.database_url.strip()
        if url.startswith("postgres://"):
            return url.replace("postgres://", "postgresql+psycopg2://", 1)
        if url.startswith("postgresql://") and "+psycopg" not in url:
            return url.replace("postgresql://", "postgresql+psycopg2://", 1)
        return url

    @property
    def allowed_origins(self) -> list[str]:
        """Support comma-separated origins in FRONTEND_ORIGIN."""
        return [o.strip() for o in self.frontend_origin.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
