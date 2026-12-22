"""Shared FastAPI dependencies: settings, vault, current user, rate limits, audit."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from .config import Settings
from .database import get_db
from .models import AuditLog, Profile, User
from .security import RateLimiter, Vault, decode_session_token, truncate_ip

COOKIE_NAME = "mm_session"


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def get_vault(request: Request) -> Vault:
    return request.app.state.vault


def get_limiter(request: Request) -> RateLimiter:
    return request.app.state.limiter


def client_ip(request: Request) -> str:
    # We deliberately do not trust X-Forwarded-For unless a trusted proxy is
    # configured in front of the app; otherwise clients could spoof their IP
    # to dodge rate limits.
    return request.client.host if request.client else "unknown"


def enforce(request: Request, name: str, limit: tuple[int, int], key: str | None = None) -> None:
    wait = get_limiter(request).check(f"{name}:{key or client_ip(request)}", *limit)
    if wait:
        raise HTTPException(status_code=429, detail="Too many requests. Please wait and try again.",
                            headers={"Retry-After": str(wait)})


def audit(db: Session, request: Request, event: str, user_id: str | None = None) -> None:
    db.add(AuditLog(user_id=user_id, event=event, ip=truncate_ip(client_ip(request)),
                    created_at=datetime.now(timezone.utc)))
    db.commit()


def set_session_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(COOKIE_NAME, token, max_age=settings.session_hours * 3600, httponly=True,
                        secure=settings.cookie_secure, samesite="strict", path="/")


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(COOKIE_NAME, path="/", httponly=True, secure=settings.cookie_secure, samesite="strict")


def current_user(request: Request, db: Session = Depends(get_db),
                 settings: Settings = Depends(get_settings_dep)) -> User:
    token = request.cookies.get(COOKIE_NAME)
    unauthorized = HTTPException(status_code=401, detail="Please sign in.")
    if not token:
        raise unauthorized
    claims = decode_session_token(settings, token)
    if not claims:
        raise unauthorized
    user = db.get(User, claims["sub"])
    if user is None or claims.get("tv") != user.token_version:
        raise unauthorized
    return user


def owned_profile(db: Session, user: User, profile_id: str) -> Profile:
    """Return the profile only if it belongs to `user`. A profile that belongs to
    someone else looks exactly like one that does not exist (404), so ids cannot
    be probed."""
    profile = db.get(Profile, profile_id)
    if profile is None or profile.user_id != user.id:
        raise HTTPException(status_code=404, detail="Profile not found.")
    return profile
