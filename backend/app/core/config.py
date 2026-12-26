"""Application settings, read from environment variables.

Why environment variables? The same code runs on your Mac, in Docker, in CI and
(later) on a hosted demo. Only the *settings* change between those places, and
secrets must never be written into the code. Pydantic Settings reads each value
from the environment (or a `.env` file), checks its type, and fails early with a
clear message if something is wrong.

Every variable is documented in the repository's `.env.example`.
"""

import re
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- General -------------------------------------------------------------
    app_name: str = "Relay"
    app_env: Literal["development", "test", "production"] = "development"
    app_version: str = "0.1.0"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # Browsers may only call the API from these origins (CORS).
    # In development the Next.js app proxies /api, so this is a safety net.
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000"]
    )

    # Address of the web app, used to build links in emails (invites, resets).
    app_base_url: str = "http://localhost:3000"

    # --- PostgreSQL ------------------------------------------------------------
    # "postgresql+psycopg" tells SQLAlchemy to use the psycopg (v3) driver.
    database_url: str = "postgresql+psycopg://relay:relay@localhost:5432/relay"
    # The API switches to this limited database role on every connection
    # (`SET ROLE`), so PostgreSQL's row-level security applies to it.
    # Migrations run as the database owner instead. See docs/SECURITY.md.
    # Empty = don't switch (only for special setups; RLS is then not enforced).
    db_app_role: str = "relay_app"

    # --- Sign-in sessions (Phase 2) ---------------------------------------------
    session_cookie_name: str = "relay_session"
    csrf_cookie_name: str = "relay_csrf"
    # True = cookies only travel over HTTPS. Must be true in production.
    session_cookie_secure: bool = False
    session_idle_hours: int = Field(default=12, ge=1)  # signed out after 12 h idle
    session_max_days: int = Field(default=7, ge=1)  # ...and after 7 days at most
    session_remember_days: int = Field(default=30, ge=1)  # "Remember me for 30 days"
    login_max_failures: int = Field(default=5, ge=1)
    login_lockout_minutes: int = Field(default=15, ge=1)
    invitation_valid_days: int = Field(default=7, ge=1)
    password_reset_valid_minutes: int = Field(default=60, ge=5)
    email_verification_valid_hours: int = Field(default=48, ge=1)
    # The browser talks to Next.js, which forwards to the API and adds
    # X-Forwarded-For. Trust it only while the API is not reachable directly
    # from other machines (Docker binds it to 127.0.0.1).
    trust_proxy_headers: bool = True
    # "redis" in real use; "memory" for unit tests.
    rate_limit_backend: Literal["redis", "memory"] = "redis"

    # --- Redis / Celery --------------------------------------------------------
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str | None = None  # defaults to redis_url

    # --- Ollama (local AI runtime, runs natively on the Mac) -------------------
    ollama_base_url: str = "http://localhost:11434"
    # Model used until an Admin picks another one on the AI Agent page.
    ai_default_model: str = "llama3.2:3b"
    # ollama = the real local model; rules = a simple built-in extractor
    # (no AI at all) for demos on machines without Ollama.
    ai_provider: Literal["ollama", "rules"] = "ollama"
    ai_connect_timeout_seconds: float = Field(default=5.0, gt=0)
    # celery = AI jobs go to the worker (normal)
    # off    = nothing is queued; tests call the job function directly
    ai_task_mode: Literal["celery", "off"] = "celery"

    # --- Email (Mailpit in development) ---------------------------------------
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    email_from: str = "Relay <no-reply@relay.local>"
    # celery = queue the email and let the worker send it (normal)
    # sync   = send during the request (handy for debugging)
    # memory = keep emails in a Python list (unit tests)
    email_backend: Literal["celery", "sync", "memory"] = "celery"
    # Safety switch: Relay refuses to send through any SMTP server except the
    # local Mailpit unless you turn this on on purpose.
    allow_external_smtp: bool = False

    # --- Health checks ---------------------------------------------------------
    health_check_timeout_seconds: float = 2.0

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        """Allow CORS_ORIGINS="http://a,http://b" as well as a JSON list."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("db_app_role")
    @classmethod
    def check_role_name(cls, value: str) -> str:
        # The name is put into a SQL statement, so allow only safe characters.
        if value and not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", value):
            raise ValueError("db_app_role may only contain a-z, 0-9 and _")
        return value

    @model_validator(mode="after")
    def check_production_safety(self) -> "Settings":
        if self.app_env == "production" and not self.session_cookie_secure:
            raise ValueError("SESSION_COOKIE_SECURE must be true when APP_ENV=production")
        return self

    @property
    def broker_url(self) -> str:
        return self.celery_broker_url or self.redis_url

    @property
    def is_development(self) -> bool:
        return self.app_env == "development"


@lru_cache
def get_settings() -> Settings:
    """Return one shared Settings object (read the environment only once)."""
    return Settings()
