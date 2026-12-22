"""Application settings, loaded once from environment variables.

Secrets never live in source code. In production the app refuses to start
unless every security-relevant setting is present and sane.
"""
from __future__ import annotations

import json
import os
import secrets
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

APP_VERSION = "2.3.0"

# The ten languages the interface and reports support.
LANGUAGES: dict[str, str] = {
    "English": "en-IN",
    "Hindi": "hi-IN",
    "Marathi": "mr-IN",
    "Gujarati": "gu-IN",
    "Bengali": "bn-IN",
    "Tamil": "ta-IN",
    "Telugu": "te-IN",
    "Kannada": "kn-IN",
    "Malayalam": "ml-IN",
    "Punjabi": "pa-IN",
}


def _bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def _list(name: str, default: str) -> list[str]:
    return [p.strip() for p in os.environ.get(name, default).split(",") if p.strip()]


class ConfigError(RuntimeError):
    """Raised when the configuration is unsafe to run with."""


def _dev_secrets() -> dict[str, str]:
    """Development convenience: create random secrets once and keep them in a
    git-ignored file, so local data stays readable across restarts.
    Never used when ENV=production."""
    from cryptography.fernet import Fernet

    path = BASE_DIR / "data" / ".dev_secrets.json"
    if path.exists():
        return json.loads(path.read_text())
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "JWT_SECRET": secrets.token_urlsafe(48),
        "DATA_ENCRYPTION_KEYS": Fernet.generate_key().decode(),
    }
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump(data, fh)
    return data


@dataclass(frozen=True)
class Settings:
    env: str = "development"
    database_url: str = ""
    jwt_secret: str = ""
    encryption_keys: tuple[str, ...] = ()
    gemini_api_key: str = ""
    gemini_models: tuple[str, ...] = ()
    cors_origins: tuple[str, ...] = ()
    max_upload_bytes: int = 8 * 1024 * 1024
    session_hours: int = 8
    cookie_secure: bool = False
    registration_open: bool = True
    demo_mode: bool = False          # public sample-only server: no accounts, no uploads, no AI
    frontend_dist: str = ""          # folder with the built website; when set, this server also serves it
    scrypt_n: int = 2**15
    max_profiles_per_user: int = 10
    max_records_per_user: int = 500
    # rate limits: (max requests, window seconds)
    limit_global: tuple[int, int] = (300, 60)
    limit_register: tuple[int, int] = (5, 600)
    limit_login: tuple[int, int] = (10, 60)
    limit_upload_minute: tuple[int, int] = (6, 60)
    limit_upload_day: tuple[int, int] = (60, 86400)
    limit_light: tuple[int, int] = (30, 60)
    lockout_threshold: int = 5
    lockout_minutes: int = 15
    extra: dict = field(default_factory=dict)

    @property
    def is_production(self) -> bool:
        return self.env == "production"

    @property
    def ai_configured(self) -> bool:
        return bool(self.gemini_api_key)


def _build() -> Settings:
    env = os.environ.get("ENV", "development").strip().lower()
    if env not in {"development", "production", "test"}:
        raise ConfigError("ENV must be development, production or test")

    jwt_secret = os.environ.get("JWT_SECRET", "")
    keys = tuple(_list("DATA_ENCRYPTION_KEYS", ""))
    if env == "development" and (not jwt_secret or not keys):
        dev = _dev_secrets()
        jwt_secret = jwt_secret or dev["JWT_SECRET"]
        keys = keys or tuple(dev["DATA_ENCRYPTION_KEYS"].split(","))
    if env == "test":
        jwt_secret = jwt_secret or "test-secret-" + "x" * 40
        if not keys:
            from cryptography.fernet import Fernet

            keys = (Fernet.generate_key().decode(),)

    demo = _bool("DEMO_MODE", False)
    if demo and env == "production" and (not jwt_secret or not keys):
        # A demo stores no user data, so throw-away secrets are safe (they change on every restart).
        from cryptography.fernet import Fernet

        jwt_secret = jwt_secret or secrets.token_urlsafe(48)
        keys = keys or (Fernet.generate_key().decode(),)

    db_default = f"sqlite:///{BASE_DIR / 'data' / 'medimitra.db'}"
    cors = tuple(_list("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"))

    settings = Settings(
        env=env,
        database_url=os.environ.get("DATABASE_URL", db_default),
        jwt_secret=jwt_secret,
        encryption_keys=keys,
        gemini_api_key="" if demo else os.environ.get("GEMINI_API_KEY", "").strip(),   # a public demo never spends your AI quota
        gemini_models=tuple(_list("GEMINI_MODELS", "")),
        cors_origins=cors,
        max_upload_bytes=_int("MAX_UPLOAD_MB", 8) * 1024 * 1024,
        session_hours=_int("SESSION_HOURS", 8),
        cookie_secure=_bool("COOKIE_SECURE", env == "production"),
        registration_open=False if demo else _bool("REGISTRATION_OPEN", True),
        demo_mode=demo,
        frontend_dist=os.environ.get("FRONTEND_DIST", "").strip(),
        scrypt_n=_int("SCRYPT_N", 2**15),
    )
    _validate(settings)
    return settings


def _validate(s: Settings) -> None:
    problems: list[str] = []
    if len(s.jwt_secret) < 32:
        problems.append("JWT_SECRET must be set and at least 32 characters")
    if not s.encryption_keys:
        problems.append("DATA_ENCRYPTION_KEYS must be set (see .env.example)")
    if "*" in s.cors_origins:
        problems.append("CORS_ORIGINS must not contain '*' (cookies are used)")
    if s.is_production:
        if not s.cookie_secure:
            problems.append("COOKIE_SECURE must be true in production (serve over HTTPS)")
        if any(o.startswith("http://") and "localhost" not in o and "127.0.0.1" not in o
               for o in s.cors_origins):
            problems.append("CORS_ORIGINS must use https:// in production")
    if problems:
        raise ConfigError("Unsafe configuration: " + "; ".join(problems))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return _build()


def reload_settings() -> Settings:
    """Used by tests after changing environment variables."""
    get_settings.cache_clear()
    return get_settings()
