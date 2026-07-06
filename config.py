import secrets
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "sqlite:///./nexus.db"
    # Override in production: generate with `secrets.token_hex(32)`
    secret_key: str = "dev-secret-key-change-in-production"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 30
    # Tailscale-only for now; set to 0.0.0.0 when internet access is needed
    host: str = "100.64.0.1"
    port: int = 8900
    # Set NEXUS_RATE_LIMIT_ENABLED=0 to disable rate limiting (e.g. in tests)
    rate_limit_enabled: bool = True
    # CORS: override with NEXUS_CORS_ORIGINS='["https://app.example.com"]' for production
    cors_origins: list[str] = ["*"]

    model_config = {"env_file": ".env", "env_prefix": "NEXUS_"}


settings = Settings()
