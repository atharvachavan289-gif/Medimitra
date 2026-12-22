"""Documents (prescriptions / lab reports), records, trends, the public sample
and stateless helpers (re-analyse, calendar export)."""
from __future__ import annotations

from datetime import date, datetime, timezone

from fastapi import (APIRouter, Depends, File, Form, HTTPException, Query, Request, Response,
                     UploadFile)
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import APP_VERSION, LANGUAGES, Settings
from ..data.labs_data import CATALOG_BY_ID
from ..database import get_db
from ..deps import (audit, current_user, enforce, get_settings_dep, get_vault, owned_profile)
from ..models import Record, User, as_utc
from ..schemas import CalendarIn, RecheckIn, TestRemindersIn
from ..security import Vault, clean_text
from ..services import drugs, labs
from ..services.analysis import analyze_document
from ..services.demo import SAMPLE_ROWS
from ..services.extraction import ExtractionError
from ..services.ics import build_ics, build_test_reminders_ics
from ..services.translate import Translator, localize
from ..uploads import read_upload
from .profiles import profile_data

router = APIRouter(prefix="/api", tags=["records"])


# ------------------------------------------------------------------ helpers
def _language(value: str) -> str:
    if value not in LANGUAGES:
        raise HTTPException(status_code=422, detail="Unsupported language.")
    return value


def _translator(request: Request) -> Translator:
    return request.app.state.translator


def _decrypt(vault: Vault, token: str) -> dict:
    try:
        return vault.decrypt_json(token)
    except ValueError:
        raise HTTPException(status_code=500, detail="This record could not be opened.")


def _view(rec: Record, payload: dict, pdata: dict, language: str, translator: Translator, db: Session) -> dict:
    """Analysis is recomputed on every view from the stored rows, so improved
    rules and profile changes (e.g. a newly added allergy) apply to old records."""
    analysis = analyze_document(payload["rows"], pdata)
    localized, meta = localize(analysis, language, translator, db)
    return {
        "id": rec.id, "profile_id": rec.profile_id, "created_at": as_utc(rec.created_at).isoformat(),
        "title": payload.get("title"), "edited": bool(payload.get("edited")), "language": language,
        "translation": meta, "analysis": localized, "rows": payload["rows"], "sample": False,
    }


def _owned_record(db: Session, user: User, record_id: str) -> Record:
    rec = db.get(Record, record_id)
    if rec is None or rec.user_id != user.id:
        raise HTTPException(status_code=404, detail="Record not found.")
    return rec


def _default_title(rows: dict) -> str:
    return f"Document {date.today().strftime('%d %b %Y')}"


# ------------------------------------------------------------------- meta
@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/meta")
def meta(settings: Settings = Depends(get_settings_dep)):
    return {
        "version": APP_VERSION,
        "ai_configured": settings.ai_configured,
        "registration_open": settings.registration_open,
        "demo_mode": settings.demo_mode,
        "max_upload_mb": settings.max_upload_bytes // (1024 * 1024),
        "languages": [{"name": n, "speech": s} for n, s in LANGUAGES.items()],
        "tests_supported": len(CATALOG_BY_ID),
    }


# ----------------------------------------------------------------- upload
@router.post("/documents")
def upload_document(request: Request, response: Response,
                    file: UploadFile = File(...), profile_id: str = Form(...),
                    language: str = Form("English"), title: str = Form(""),
                    user: User = Depends(current_user), db: Session = Depends(get_db),
                    settings: Settings = Depends(get_settings_dep), vault: Vault = Depends(get_vault)):
    language = _language(language)
    enforce(request, "upload-min", settings.limit_upload_minute, key=user.id)
    enforce(request, "upload-day", settings.limit_upload_day, key=user.id)
    profile = owned_profile(db, user, profile_id)
    data, mime = read_upload(file, settings.max_upload_bytes)

    mac = vault.file_mac(user.id, profile.id, "document", data)
    existing = db.scalar(select(Record).where(Record.user_id == user.id, Record.profile_id == profile.id,
                                              Record.kind == "document", Record.file_mac == mac))
    pdata = profile_data(vault, profile)
    if existing:  # same file uploaded again: no AI call, no duplicate
        return {**_view(existing, _decrypt(vault, existing.payload_enc), pdata, language,
                        _translator(request), db), "cached": True}

    if db.scalar(select(func.count()).select_from(Record).where(Record.user_id == user.id)) >= settings.max_records_per_user:
        raise HTTPException(status_code=409, detail="Record limit reached. Delete old records first.")
    extractor = request.app.state.extractor
    if extractor is None:
        raise HTTPException(status_code=503,
                            detail="Document reading is not configured on this server. Try the sample instead.")
    try:
        doc = extractor.extract_document(data, mime)
    except ExtractionError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.user_message)
    if not doc.medicines and not doc.tests:
        raise HTTPException(status_code=422,
                            detail="We could not find any medicines or test results in that document.")

    rows = doc.model_dump()
    payload = {"rows": rows, "title": clean_text(title, 60) or _default_title(rows), "edited": False}
    rec = Record(user_id=user.id, profile_id=profile.id, kind="document", file_mac=mac,
                 payload_enc=vault.encrypt_json(payload))
    try:
        db.add(rec)
        db.commit()
    except IntegrityError:  # two identical uploads raced; keep the first
        db.rollback()
        rec = db.scalar(select(Record).where(Record.user_id == user.id, Record.file_mac == mac))
    audit(db, request, "upload", user.id)
    response.status_code = 201
    return {**_view(rec, payload, pdata, language, _translator(request), db), "cached": False}


# ----------------------------------------------------------------- records
@router.get("/records")
def list_records(request: Request, profile_id: str | None = Query(default=None),
                 user: User = Depends(current_user), db: Session = Depends(get_db),
                 vault: Vault = Depends(get_vault)):
    q = select(Record).where(Record.user_id == user.id).order_by(Record.created_at.desc()).limit(200)
    if profile_id:
        q = q.where(Record.profile_id == owned_profile(db, user, profile_id).id)
    out = []
    pcache: dict[str, dict] = {}
    for rec in db.scalars(q):
        payload = _decrypt(vault, rec.payload_enc)
        if rec.profile_id not in pcache:
            pcache[rec.profile_id] = profile_data(vault, rec.profile)
        a = analyze_document(payload["rows"], pcache[rec.profile_id])
        s = a["summary"]
        out.append({
            "id": rec.id, "profile_id": rec.profile_id, "created_at": as_utc(rec.created_at).isoformat(),
            "title": payload.get("title"), "report_date": a["report_date"], "edited": bool(payload.get("edited")),
            "medicines": s["medicines"], "tests": s["tests"]["total"], "serious_warnings": s["serious_warnings"],
            "abnormal": s["tests"]["low"] + s["tests"]["high"], "urgent": s["tests"]["urgent"],
        })
    return out


@router.get("/records/{record_id}")
def get_record(record_id: str, request: Request, language: str = Query("English"),
               user: User = Depends(current_user), db: Session = Depends(get_db), vault: Vault = Depends(get_vault)):
    rec = _owned_record(db, user, record_id)
    return _view(rec, _decrypt(vault, rec.payload_enc), profile_data(vault, rec.profile),
                 _language(language), _translator(request), db)


@router.put("/records/{record_id}")
def recheck_record(record_id: str, body: RecheckIn, request: Request, language: str = Query("English"),
                   user: User = Depends(current_user), db: Session = Depends(get_db), vault: Vault = Depends(get_vault)):
    """Save the user's corrections and re-run every safety and range check.
    Uses no AI: this is the deterministic engine on verified data."""
    enforce(request, "recheck", (60, 60), key=user.id)
    rec = _owned_record(db, user, record_id)
    payload = _decrypt(vault, rec.payload_enc)
    rows = {
        "patient": payload["rows"].get("patient") or {},
        "report_date": body.report_date.isoformat() if body.report_date else None,
        "medicines": [{**m.model_dump(), "legibility": "clear"} for m in body.medicines],
        "tests": [t.model_dump() for t in body.tests],
    }
    payload.update(rows=rows, edited=True)
    if body.title is not None:
        payload["title"] = clean_text(body.title, 60) or payload.get("title")
    rec.payload_enc = vault.encrypt_json(payload)
    db.commit()
    audit(db, request, "record_edited", user.id)
    return _view(rec, payload, profile_data(vault, rec.profile), _language(language), _translator(request), db)


@router.delete("/records/{record_id}")
def delete_record(record_id: str, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    rec = _owned_record(db, user, record_id)
    db.delete(rec)
    db.commit()
    audit(db, request, "record_deleted", user.id)
    return {"ok": True}


# ------------------------------------------------------------------ trends
@router.get("/profiles/{profile_id}/trends")
def trends(profile_id: str, user: User = Depends(current_user), db: Session = Depends(get_db),
           vault: Vault = Depends(get_vault)):
    """Each test's values over time across all of a person's lab reports."""
    profile = owned_profile(db, user, profile_id)
    pdata = profile_data(vault, profile)
    age = date.today().year - pdata["birth_year"] if isinstance(pdata.get("birth_year"), int) else None
    series: dict[str, list[dict]] = {}
    for rec in db.scalars(select(Record).where(Record.profile_id == profile.id).order_by(Record.created_at)):
        payload = _decrypt(vault, rec.payload_enc)
        a = analyze_document(payload["rows"], pdata)
        when = a["report_date"] or as_utc(rec.created_at).date().isoformat()
        for t in a["tests"]:
            if t["test_id"] and t["canonical_value"] is not None and t["qualifier"] is None:
                series.setdefault(t["test_id"], []).append(
                    {"date": when, "value": t["canonical_value"], "status": t["status"], "record_id": rec.id})
    out = []
    for tid, points in series.items():
        test = CATALOG_BY_ID[tid]
        rng, _ = labs.builtin_range(test, pdata.get("sex"), age)
        points.sort(key=lambda p: p["date"])
        out.append({"test_id": tid, "name": test["name"], "unit": test["unit"],
                    "range": {"low": rng[0], "high": rng[1]} if rng else None, "points": points})
    out.sort(key=lambda s: (-len(s["points"]), s["name"]))
    return {"profile_id": profile.id, "tests": out}


# ------------------------------------------------ public, stateless helpers
class AnalyzeIn(RecheckIn):
    language: str = "English"
    sex: str | None = Field(default=None, pattern="^(male|female)$")


@router.post("/demo")
def demo(request: Request, language: str = Query("English"), sex: str | None = Query(default=None, pattern="^(male|female)$"),
         db: Session = Depends(get_db), settings: Settings = Depends(get_settings_dep)):
    """Runs the real engines on a built-in sample. Nothing is stored."""
    enforce(request, "demo", settings.limit_light)
    language = _language(language)
    pdata = {"name": "Sample", "sex": sex, "birth_year": None, "allergies": []}
    analysis = analyze_document(SAMPLE_ROWS, pdata)
    localized, meta_ = localize(analysis, language, _translator(request), db)
    return {"id": None, "profile_id": None, "created_at": datetime.now(timezone.utc).isoformat(),
            "title": "Sample document", "edited": False, "language": language, "translation": meta_,
            "analysis": localized, "rows": SAMPLE_ROWS, "sample": True}


@router.post("/analyze")
def analyze(body: AnalyzeIn, request: Request, db: Session = Depends(get_db),
            settings: Settings = Depends(get_settings_dep)):
    """Re-run the checks on edited rows without saving (used by the sample)."""
    enforce(request, "analyze", settings.limit_light)
    language = _language(body.language)
    rows = {"patient": {}, "report_date": body.report_date.isoformat() if body.report_date else None,
            "medicines": [{**m.model_dump(), "legibility": "clear"} for m in body.medicines],
            "tests": [t.model_dump() for t in body.tests]}
    analysis = analyze_document(rows, {"sex": body.sex, "allergies": [], "birth_year": None})
    localized, meta_ = localize(analysis, language, _translator(request), db)
    return {"id": None, "profile_id": None, "created_at": datetime.now(timezone.utc).isoformat(),
            "title": "Sample document", "edited": True, "language": language, "translation": meta_,
            "analysis": localized, "rows": rows, "sample": True}


@router.post("/calendar")
def calendar(body: CalendarIn, request: Request, settings: Settings = Depends(get_settings_dep)):
    """Medicine reminders as an .ics file (works with Google, Apple, Outlook calendars)."""
    enforce(request, "calendar", settings.limit_light)
    items = drugs.build_medicine_items([m.model_dump() for m in body.medicines])
    meds = [{"name": i["name_as_written"], "strength": i["strength"], "schedule": i["schedule"]} for i in items]
    text, events = build_ics(meds, body.language, body.start_date or date.today(), body.days)
    if events == 0:
        raise HTTPException(status_code=422,
                            detail="No medicine has a fixed daily schedule to turn into reminders.")
    return Response(text, media_type="text/calendar; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="medimitra-reminders.ics"'})


@router.post("/calendar/tests")
def test_reminders(body: TestRemindersIn, request: Request, settings: Settings = Depends(get_settings_dep)):
    """Recurring "test due" reminders (.ics). The interval is the user's choice."""
    enforce(request, "calendar", settings.limit_light)
    text, _ = build_test_reminders_ics([r.model_dump() for r in body.reminders], body.language, date.today())
    return Response(text, media_type="text/calendar; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="medimitra-test-reminders.ics"'})
