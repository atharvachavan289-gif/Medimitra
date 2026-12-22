"""Profiles = the people records belong to (you, a parent, a child)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import Settings
from ..database import get_db
from ..deps import audit, current_user, get_settings_dep, get_vault, owned_profile
from ..models import Profile, User, as_utc
from ..schemas import ProfileIn
from ..security import Vault

router = APIRouter(prefix="/api/profiles", tags=["profiles"])


def profile_view(vault: Vault, p: Profile) -> dict:
    data = vault.decrypt_json(p.data_enc)
    return {"id": p.id, **data, "created_at": as_utc(p.created_at).isoformat()}


def profile_data(vault: Vault, p: Profile) -> dict:
    return vault.decrypt_json(p.data_enc)


@router.get("")
def list_profiles(user: User = Depends(current_user), db: Session = Depends(get_db), vault: Vault = Depends(get_vault)):
    rows = db.scalars(select(Profile).where(Profile.user_id == user.id).order_by(Profile.created_at)).all()
    return [profile_view(vault, p) for p in rows]


@router.post("", status_code=201)
def create_profile(body: ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db),
                   vault: Vault = Depends(get_vault), settings: Settings = Depends(get_settings_dep)):
    count = db.scalar(select(func.count()).select_from(Profile).where(Profile.user_id == user.id))
    if count >= settings.max_profiles_per_user:
        raise HTTPException(status_code=409, detail="Profile limit reached.")
    p = Profile(user_id=user.id, data_enc=vault.encrypt_json(body.model_dump()))
    db.add(p)
    db.commit()
    return profile_view(vault, p)


@router.put("/{profile_id}")
def update_profile(profile_id: str, body: ProfileIn, user: User = Depends(current_user),
                   db: Session = Depends(get_db), vault: Vault = Depends(get_vault)):
    p = owned_profile(db, user, profile_id)
    p.data_enc = vault.encrypt_json(body.model_dump())
    db.commit()
    return profile_view(vault, p)


@router.delete("/{profile_id}")
def delete_profile(profile_id: str, request: Request, user: User = Depends(current_user),
                   db: Session = Depends(get_db)):
    p = owned_profile(db, user, profile_id)
    if db.scalar(select(func.count()).select_from(Profile).where(Profile.user_id == user.id)) <= 1:
        raise HTTPException(status_code=409, detail="You need at least one profile.")
    db.delete(p)  # records are removed by the database cascade
    db.commit()
    audit(db, request, "profile_deleted", user.id)
    return {"ok": True}
