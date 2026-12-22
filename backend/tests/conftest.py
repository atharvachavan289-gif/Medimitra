"""Test setup. Environment is fixed *before* the app is imported so tests never
touch a real database, real secrets or the network."""
import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="medimitra-test-")
os.environ.update({
    "ENV": "test",
    "DATABASE_URL": f"sqlite:///{_TMP}/test.db",
    "SCRYPT_N": "1024",           # fast hashing in tests; production default is 2**15
    "CORS_ORIGINS": "http://localhost:5173",
})
os.environ.pop("GEMINI_API_KEY", None)  # tests must never call a real AI

import dataclasses  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.database import Base, engine  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.demo import SAMPLE_ROWS  # noqa: E402
from app.services.extraction import DocumentExtraction, ExtractionError  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 200
PDF = b"%PDF-1.4\n" + b"0" * 200
HEADERS = {"X-Requested-With": "MediMitra"}
GOOD_PASSWORD = "correct-horse-9battery"


class FakeExtractor:
    """Stands in for Gemini: deterministic, offline, counts its calls."""

    def __init__(self, rows=None, fail: str | None = None):
        self.rows = rows or SAMPLE_ROWS
        self.fail = fail
        self.extract_calls = 0
        self.translate_calls = 0

    def extract_document(self, data, mime_type):
        self.extract_calls += 1
        if self.fail:
            raise ExtractionError(self.fail)
        return DocumentExtraction.model_validate(self.rows)

    def batch_translate(self, texts, language):
        self.translate_calls += 1
        return [f"[{language}] {t}" for t in texts]


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(bind=engine)
    from app import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture()
def make_client():
    clients = []

    def _make(extractor="default", **overrides):
        settings = dataclasses.replace(get_settings(), **overrides)
        ex = FakeExtractor() if extractor == "default" else extractor
        app = create_app(settings, extractor=ex)
        client = TestClient(app, headers=HEADERS)
        client.fake = ex
        client.app_settings = settings
        clients.append(client)
        return client

    yield _make
    for c in clients:
        c.close()


@pytest.fixture()
def client(make_client):
    return make_client()


def register(client, email="alice@example.com", password=GOOD_PASSWORD):
    r = client.post("/api/auth/register", json={"email": email, "password": password})
    assert r.status_code == 201, r.text
    return r


def default_profile(client):
    return client.get("/api/profiles").json()[0]["id"]


def upload(client, profile_id, data=PNG, name="rx.png", language="English"):
    return client.post("/api/documents", data={"profile_id": profile_id, "language": language},
                       files={"file": (name, data, "application/octet-stream")})
