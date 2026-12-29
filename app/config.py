"""Typed settings loaded from environment / .env. Import `settings` everywhere."""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["dev", "staging", "prod", "test"] = "dev"
    log_level: str = "INFO"
    secret_key: str = "dev-secret-not-for-production"
    auth_mode: Literal["dev", "jwt"] = "dev"
    jwt_issuer: str = ""
    jwt_audience: str = ""
    jwt_jwks_url: str = ""

    database_url: str = "sqlite:///./travel.db"
    redis_url: str = ""
    run_mode: Literal["inline", "worker"] = "inline"

    llm_primary_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    llm_primary_api_key: str = ""
    llm_primary_model: str = "gemini-3.8-flash"
    llm_fallback_base_url: str = ""
    llm_fallback_api_key: str = ""
    llm_fallback_model: str = ""
    llm_primary_cost_per_1k_in: float = 0.0005
    llm_primary_cost_per_1k_out: float = 0.0030
    llm_fallback_cost_per_1k_in: float = 0.0
    llm_fallback_cost_per_1k_out: float = 0.0

    open_meteo_api_key: str = ""
    google_places_api_key: str = ""
    osrm_base_url: str = "https://router.project-osrm.org"
    fx_api_url: str = "https://open.er-api.com/v6/latest"
    http_user_agent: str = "travel-planner/0.1 (+https://github.com/Rishabh-Pipalwa/ai-travel-planner)"

    free_plans_per_month: int = 2
    rate_limit_per_minute: int = 20
    agent_max_steps: int = 12
    agent_timeout_seconds: int = 90
    max_user_message_chars: int = 2000
    max_tool_result_chars: int = 6000

    # Comma-separated browser origins allowed to call the API directly (the Next.js app
    # proxies same-origin, so this only matters for other front ends and local tooling).
    allowed_origins: str = "http://localhost:3000"

    # OpenTelemetry: unset = no-op. Base URL of an OTLP/HTTP collector, e.g. http://otel:4318
    otel_exporter_otlp_endpoint: str = ""
    otel_service_name: str = "travel-planner"

    @property
    def is_prod(self) -> bool:
        return self.app_env == "prod"

    @property
    def allowed_origins_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.allowed_origins.split(",") if o.strip()]

    def validate_for_prod(self) -> list[str]:
        """Return the misconfigurations that must block a production boot."""
        problems: list[str] = []
        if not self.is_prod:
            return problems
        if self.auth_mode != "jwt":
            problems.append("AUTH_MODE must be 'jwt' in prod")
        if "*" in self.allowed_origins_list or not self.allowed_origins_list:
            problems.append("ALLOWED_ORIGINS must list explicit https origins in prod")
        elif any(not o.startswith("https://") for o in self.allowed_origins_list):
            problems.append("ALLOWED_ORIGINS must be https:// origins in prod")
        if self.secret_key.startswith("dev-") or len(self.secret_key) < 32:
            problems.append("SECRET_KEY must be a random value of at least 32 chars")
        if self.database_url.startswith("sqlite"):
            problems.append("DATABASE_URL must point at Postgres in prod")
        if not self.redis_url:
            problems.append("REDIS_URL is required in prod (rate limits and cache)")
        if self.run_mode != "worker":
            problems.append("RUN_MODE must be 'worker' in prod")
        if not self.llm_primary_api_key:
            problems.append("LLM_PRIMARY_API_KEY is required")
        if not self.open_meteo_api_key:
            problems.append("OPEN_METEO_API_KEY is required (free tier is non-commercial)")
        if not self.google_places_api_key:
            problems.append("GOOGLE_PLACES_API_KEY is required (Wikipedia fallback is dev only)")
        return problems


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
