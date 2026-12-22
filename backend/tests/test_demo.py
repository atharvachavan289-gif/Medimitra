"""Public sample-only server: no accounts, no AI, throw-away secrets, serves the website, ready-made translations."""
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import config
from app.database import Base
from app.main import create_app
from app.models import TranslationCache
from app.services.translate import seed_sample_translations

HEADERS = {"X-Requested-With": "MediMitra"}


def demo_env(monkeypatch, tmp_path, **extra):
    site = tmp_path / "site"
    (site / "assets").mkdir(parents=True)
    (site / "index.html").write_text("<!doctype html><title>MediMitra</title><div id=root></div>")
    (site / "assets" / "app.js").write_text("console.log(1)")
    (tmp_path / "secret.txt").write_text("do not serve me")
    env = {"ENV": "production", "DEMO_MODE": "true", "FRONTEND_DIST": str(site), "GEMINI_API_KEY": "should-be-ignored",
           "CORS_ORIGINS": "https://demo.example.org", "COOKIE_SECURE": "true", **extra}
    for k in ("JWT_SECRET", "DATA_ENCRYPTION_KEYS"):
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    return config.reload_settings()


@pytest.fixture
def demo(monkeypatch, tmp_path):
    settings = demo_env(monkeypatch, tmp_path)
    yield TestClient(create_app(settings, extractor=None)), settings
    for k in ("ENV", "DEMO_MODE", "FRONTEND_DIST", "GEMINI_API_KEY", "CORS_ORIGINS", "COOKIE_SECURE"):
        monkeypatch.delenv(k, raising=False)
    config.reload_settings()


def test_demo_starts_in_production_without_secrets_and_ignores_the_ai_key(demo):
    _, s = demo
    assert s.demo_mode and s.is_production and len(s.jwt_secret) >= 32 and s.encryption_keys
    assert s.gemini_api_key == "" and not s.ai_configured and not s.registration_open


def test_without_demo_mode_production_still_refuses_missing_secrets(monkeypatch):
    for k in ("JWT_SECRET", "DATA_ENCRYPTION_KEYS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("ENV", "production")
    monkeypatch.delenv("DEMO_MODE", raising=False)
    try:
        with pytest.raises(config.ConfigError):
            config.reload_settings()
    finally:
        monkeypatch.delenv("ENV", raising=False)
        config.reload_settings()


def test_registration_is_closed_and_meta_says_demo(demo):
    client, _ = demo
    r = client.post("/api/auth/register", json={"email": "a@b.co", "password": "correct horse 42 battery"}, headers=HEADERS)
    assert r.status_code in (403, 404)
    meta = client.get("/api/meta").json()
    assert meta["demo_mode"] is True and meta["registration_open"] is False and meta["ai_configured"] is False


def test_the_sample_works_and_is_the_only_way_in(demo):
    client, _ = demo
    r = client.post("/api/demo", headers=HEADERS)
    assert r.status_code == 200 and r.json()["analysis"]["medicines"]
    assert client.get("/api/records").status_code in (401, 404)


def test_the_server_also_serves_the_website_safely(demo):
    client, _ = demo
    index = client.get("/")
    assert index.status_code == 200 and "MediMitra" in index.text
    assert "default-src 'self'" in index.headers["content-security-policy"]
    assert "no-cache" in index.headers["cache-control"]
    assert client.get("/history").text == index.text                          # single-page app route
    js = client.get("/assets/app.js")
    assert js.status_code == 200 and "immutable" in js.headers["cache-control"]
    assert "do not serve" not in client.get("/../secret.txt").text
    assert "do not serve" not in client.get("/assets/../../secret.txt").text
    assert client.get("/api/nope").status_code == 404 and "MediMitra" not in client.get("/api/nope").text
    assert client.get("/api/meta").headers["content-security-policy"].startswith("default-src 'none'")


def test_ready_made_translations_are_loaded_once_and_bad_rows_are_skipped(tmp_path):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    f = tmp_path / "t.json"
    src = "Blood sugar two hours after a meal."
    f.write_text(json.dumps({"Marathi": {src: "जेवणानंतर दोन तासांनी रक्तातील साखर.", "Used to treat high blood pressure.": "Used to treat high blood pressure."},
                             "Klingon": {src: "x"}, "English": {src: "y"}}), encoding="utf-8")
    assert seed_sample_translations(factory, f) == 1          # echo, unknown language and English are refused
    assert seed_sample_translations(factory, f) == 0          # nothing duplicated
    with factory() as db:
        assert db.query(TranslationCache).count() == 1
    assert seed_sample_translations(factory, tmp_path / "missing.json") == 0
    (tmp_path / "bad.json").write_text("{not json")
    assert seed_sample_translations(factory, tmp_path / "bad.json") == 0


def test_the_baking_script_collects_every_sample_text_and_reports_gaps():
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location("bake", Path(__file__).resolve().parents[1] / "scripts" / "bake_sample_translations.py")
    bake = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bake)

    class Reader:
        def batch_translate(self, texts, language):
            return [f"[{language}] {t}" for t in texts]

    data, missing = bake.bake(Reader(), languages=["Hindi"])
    assert missing == {"Hindi": 0} and len(data["Hindi"]) > 20
    assert all(v.startswith("[Hindi] ") for v in data["Hindi"].values())

    class Broken:
        def batch_translate(self, texts, language):
            return [None] * len(texts)

    _, gaps = bake.bake(Broken(), languages=["Hindi"], tries=1)
    assert gaps["Hindi"] > 0
