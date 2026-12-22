"""Accounts: register, login, logout, delete, export."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import Settings
from ..database import get_db
from ..deps import (audit, clear_session_cookie, current_user, enforce, get_settings_dep, get_vault,
                    set_session_cookie)
from ..models import Profile, Record, User, as_utc
from ..schemas import DeleteAccountIn, LoginIn, RegisterIn
from ..security import (Vault, create_session_token, hash_password, password_problems, verify_password)

router = APIRouter(prefix="/api", tags=["account"])

_dummy_hash: str | None = None


def _dummy(settings: Settings) -> str:
    """A throw-away hash so a login for an unknown email takes as long as a real one."""
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = hash_password("not-a-real-password", settings.scrypt_n)
    return _dummy_hash


def _user_out(user: User) -> dict:
    return {"id": user.id, "email": user.email}


@router.post("/auth/register", status_code=201)
def register(body: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db),
             settings: Settings = Depends(get_settings_dep), vault: Vault = Depends(get_vault)):
    if not settings.registration_open:
        raise HTTPException(status_code=403, detail="Registration is closed.")
    enforce(request, "register", settings.limit_register)
    problems = password_problems(body.password, body.email)
    if problems:
        raise HTTPException(status_code=422, detail=" ".join(problems))
    if db.scalar(select(User).where(User.email == body.email)):
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    user = User(email=body.email, password_hash=hash_password(body.password, settings.scrypt_n))
    try:
        db.add(user)
        db.flush()
        db.add(Profile(user_id=user.id, data_enc=vault.encrypt_json(
            {"name": "Me", "sex": None, "birth_year": None, "allergies": []})))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    audit(db, request, "register", user.id)
    set_session_cookie(response, settings, create_session_token(settings, user.id, user.token_version))
    return _user_out(user)


@router.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db),
          settings: Settings = Depends(get_settings_dep)):
    enforce(request, "login", settings.limit_login)
    enforce(request, "login-account", (10, 900), key=body.email)
    failure = HTTPException(status_code=401,
                            detail="Invalid email or password, or the account is temporarily locked.")
    user = db.scalar(select(User).where(User.email == body.email))
    if user is None:
        verify_password(body.password, _dummy(settings))
        audit(db, request, "login_failed")
        raise failure
    now = datetime.now(timezone.utc)
    locked = as_utc(user.locked_until)
    if locked and locked > now:
        audit(db, request, "login_blocked", user.id)
        raise failure
    if not verify_password(body.password, user.password_hash):
        user.failed_logins += 1
        if user.failed_logins >= settings.lockout_threshold:
            user.locked_until = now + timedelta(minutes=settings.lockout_minutes)
            user.failed_logins = 0
        db.commit()
        audit(db, request, "login_failed", user.id)
        raise failure
    user.failed_logins, user.locked_until = 0, None
    db.commit()
    audit(db, request, "login_ok", user.id)
    set_session_cookie(response, settings, create_session_token(settings, user.id, user.token_version))
    return _user_out(user)


@router.post("/auth/logout")
def logout(response: Response, settings: Settings = Depends(get_settings_dep)):
    clear_session_cookie(response, settings)
    return {"ok": True}


@router.post("/auth/logout-all")
def logout_all(request: Request, response: Response, user: User = Depends(current_user),
               db: Session = Depends(get_db), settings: Settings = Depends(get_settings_dep)):
    """Invalidates every session on every device (bumps the token version)."""
    user.token_version += 1
    db.commit()
    audit(db, request, "logout_all", user.id)
    clear_session_cookie(response, settings)
    return {"ok": True}


@router.get("/auth/me")
def me(user: User = Depends(current_user)):
    return _user_out(user)


@router.delete("/account")
def delete_account(body: DeleteAccountIn, request: Request, response: Response,
                   user: User = Depends(current_user), db: Session = Depends(get_db),
                   settings: Settings = Depends(get_settings_dep)):
    """Permanently deletes the account and every profile and record (cascade)."""
    enforce(request, "delete-account", (5, 600), key=user.id)
    if not verify_password(body.password, user.password_hash):
        audit(db, request, "delete_account_denied", user.id)
        raise HTTPException(status_code=403, detail="Password is incorrect.")
    uid = user.id
    db.delete(user)
    db.commit()
    audit(db, request, "account_deleted", uid)
    clear_session_cookie(response, settings)
    return {"ok": True}


@router.get("/account/export")
def export_account(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db),
                   vault: Vault = Depends(get_vault)):
    """Everything stored about the user, decrypted, as one JSON download."""
    enforce(request, "export", (5, 600), key=user.id)
    profiles = db.scalars(select(Profile).where(Profile.user_id == user.id)).all()
    out = {"account": {"email": user.email, "created_at": as_utc(user.created_at).isoformat()}, "profiles": []}
    for p in profiles:
        recs = db.scalars(select(Record).where(Record.profile_id == p.id).order_by(Record.created_at)).all()
        out["profiles"].append({
            **vault.decrypt_json(p.data_enc),
            "records": [{"created_at": as_utc(r.created_at).isoformat(), **vault.decrypt_json(r.payload_enc)}
                        for r in recs]})
    audit(db, request, "export", user.id)
    return JSONResponse(out, headers={"Content-Disposition": 'attachment; filename="medimitra-export.json"'})
