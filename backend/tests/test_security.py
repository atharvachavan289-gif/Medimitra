"""Security tests: the things a reviewer (or an attacker) would try first."""
import sqlite3
import time
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from conftest import GOOD_PASSWORD, PNG, default_profile, register, upload
from app.config import ConfigError, Settings, _validate
from app.security import (RateLimiter, Vault, clean_text, hash_password, password_problems, truncate_ip,
                          verify_password)


# --------------------------------------------------------------- primitives
def test_password_hashing():
    h = hash_password("a-long-passphrase-1", 1024)
    assert h.startswith("scrypt$1024$8$3$") and "a-long-passphrase" not in h
    assert verify_password("a-long-passphrase-1", h)
    assert not verify_password("a-long-passphrase-2", h)
    assert hash_password("a-long-passphrase-1", 1024) != h          # unique salt each time
    for bad in ("", "plain", "scrypt$x$y", "md5$1$2$3$4$5", None):
        assert not verify_password("a-long-passphrase-1", bad or "")


def test_password_policy():
    assert password_problems("correct-horse-9battery", "a@b.co") == []
    assert password_problems("short", "a@b.co")
    assert password_problems("alicewonderland9", "alice@example.com")  # contains email name


def test_vault_encrypts_rotates_and_detects_tampering():
    from cryptography.fernet import Fernet
    k1, k2 = Fernet.generate_key().decode(), Fernet.generate_key().decode()
    v1 = Vault((k1,), "s")
    token = v1.encrypt_json({"name": "Zainab", "n": [1, 2]})
    assert "Zainab" not in token and v1.decrypt_json(token) == {"name": "Zainab", "n": [1, 2]}
    rotated = Vault((k2, k1), "s")                                   # new key first, old key still reads
    assert rotated.decrypt_json(token)["name"] == "Zainab"
    assert Vault((k2,), "s").file_mac("u", "p", "document", b"x") == Vault((k1,), "s").file_mac("u", "p", "document", b"x")
    with pytest.raises(ValueError):
        Vault((k2,), "s").decrypt_json(token)                        # wrong key
    with pytest.raises(ValueError):
        v1.decrypt_json(token[:-4] + "AAAA")                         # tampered


def test_file_mac_is_keyed_and_scoped():
    v = Vault((__import__("cryptography.fernet", fromlist=["Fernet"]).Fernet.generate_key().decode(),), "secret")
    base = v.file_mac("u1", "p1", "document", b"data")
    assert base != v.file_mac("u2", "p1", "document", b"data")       # different user
    assert base != v.file_mac("u1", "p2", "document", b"data")       # different profile
    assert base != __import__("hashlib").sha256(b"data").hexdigest()  # not a plain hash


def test_rate_limiter_window():
    rl = RateLimiter()
    assert [rl.check("k", 3, 1) for _ in range(3)] == [0, 0, 0]
    assert rl.check("k", 3, 1) > 0 and rl.check("other", 3, 1) == 0
    time.sleep(1.05)
    assert rl.check("k", 3, 1) == 0


def test_clean_text_strips_control_and_bidi_characters():
    assert clean_text("a\x00b\u202ec\r\nd") == "a b c d"
    assert clean_text("x" * 500, 10) == "x" * 10
    assert clean_text(None) == "" and clean_text("  \t ") == ""
    assert truncate_ip("203.0.113.77") == "203.0.113.0" and truncate_ip("2001:db8:1:2::1").endswith("::")


def test_unsafe_production_configuration_is_refused():
    ok = dict(jwt_secret="x" * 40, encryption_keys=("k",), cors_origins=("https://app.example.com",),
              env="production", cookie_secure=True)
    _validate(Settings(**ok))
    for change in ({"jwt_secret": "short"}, {"encryption_keys": ()}, {"cookie_secure": False},
                   {"cors_origins": ("*",)}, {"cors_origins": ("http://evil.example",)}):
        with pytest.raises(ConfigError):
            _validate(Settings(**{**ok, **change}))


# ---------------------------------------------------------------- sessions
def test_cookie_flags(client):
    r = register(client)
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/" in cookie


def test_forged_expired_and_alg_none_tokens_are_rejected(client):
    r = register(client)
    uid = client.get("/api/auth/me").json()["id"]
    secret = client.app_settings.jwt_secret
    now = datetime.now(timezone.utc)
    base = {"sub": uid, "tv": 0, "iat": now, "exp": now + timedelta(hours=1), "iss": "medimitra", "aud": "medimitra-web"}
    forged = {
        "wrong key": jwt.encode(base, "another-secret-" * 4, algorithm="HS256"),
        "expired": jwt.encode({**base, "exp": now - timedelta(minutes=1)}, secret, algorithm="HS256"),
        "wrong audience": jwt.encode({**base, "aud": "someone-else"}, secret, algorithm="HS256"),
        "no expiry": jwt.encode({k: v for k, v in base.items() if k != "exp"}, secret, algorithm="HS256"),
        "alg none": jwt.encode(base, key="", algorithm="none"),
        "garbage": "not.a.jwt",
    }
    for name, token in forged.items():
        client.cookies.clear()                  # drop the genuine session so only the forged token is sent
        client.cookies.set("mm_session", token)
        assert client.get("/api/auth/me").status_code == 401, name
    valid = jwt.encode(base, secret, algorithm="HS256")             # control: the same claims, properly signed
    client.cookies.clear()
    client.cookies.set("mm_session", valid)
    assert client.get("/api/auth/me").status_code == 200


def test_protected_routes_require_login(client):
    for method, path in [("get", "/api/profiles"), ("get", "/api/records"), ("post", "/api/documents"),
                         ("get", "/api/account/export"), ("get", "/api/auth/me"), ("post", "/api/auth/logout-all")]:
        assert getattr(client, method)(path).status_code == 401, path


# ----------------------------------------------------------- authorisation
def test_users_cannot_touch_each_others_data(make_client):
    a, b = make_client(), make_client()
    register(a, "alice@example.com")
    register(b, "bob@example.com")
    pid_a = default_profile(a)
    rid_a = upload(a, pid_a).json()["id"]

    # Bob tries everything against Alice's ids: all indistinguishable from "not found"
    assert b.get(f"/api/records/{rid_a}").status_code == 404
    assert b.put(f"/api/records/{rid_a}", json={"medicines": [], "tests": []}).status_code == 404
    assert b.delete(f"/api/records/{rid_a}").status_code == 404
    assert b.get(f"/api/profiles/{pid_a}/trends").status_code == 404
    assert b.put(f"/api/profiles/{pid_a}", json={"name": "pwned"}).status_code == 404
    assert b.delete(f"/api/profiles/{pid_a}").status_code == 404
    assert b.get("/api/records", params={"profile_id": pid_a}).status_code == 404
    assert upload(b, pid_a).status_code == 404
    assert b.get("/api/records").json() == []
    # ... and Alice's data is untouched
    assert a.get(f"/api/records/{rid_a}").status_code == 200
    assert a.get("/api/profiles").json()[0]["name"] == "Me"


def test_same_file_by_two_users_gives_separate_records(make_client):
    a, b = make_client(), make_client()
    register(a, "alice@example.com")
    register(b, "bob@example.com")
    ra = upload(a, default_profile(a)).json()["id"]
    rb = upload(b, default_profile(b)).json()["id"]
    assert ra != rb


# --------------------------------------------------------- data at rest
def test_database_never_contains_plaintext_health_data(make_client):
    from conftest import FakeExtractor
    rows = {"patient": {"name": "Zainab Khan", "age": "41", "sex": "female"}, "report_date": "2026-02-01",
            "medicines": [{"name": "Warfarin", "strength": "5 mg", "frequency": "OD"}],
            "tests": [{"name": "Hemoglobin", "value": "9.1", "unit": "g/dL"}]}
    c = make_client(extractor=FakeExtractor(rows=rows))
    register(c)
    pid = default_profile(c)
    c.put(f"/api/profiles/{pid}", json={"name": "Zainab Khan", "sex": "female", "birth_year": 1985,
                                        "allergies": ["Penicillin"]})
    upload(c, pid, name="zainab-khan-prescription.png")
    from app.database import engine
    raw = engine.raw_connection()
    try:
        dump = "\n".join(raw.iterdump())  # every table, every column
    finally:
        raw.close()
    for secret in ("Zainab", "Khan", "Warfarin", "Hemoglobin", "Penicillin", "9.1", "alice@example.com".split("@")[0] + "XX"):
        assert secret not in dump, secret
    # the email is stored (needed to log in); the password never is
    assert "alice@example.com" in dump and GOOD_PASSWORD not in dump
    assert "zainab-khan-prescription" not in dump                    # file names are not stored at all


def test_uploaded_file_bytes_are_never_persisted(make_client):
    c = make_client()
    register(c)
    marker = b"UNIQUE-MARKER-FILE-CONTENT"
    upload(c, default_profile(c), data=PNG + marker)
    from app.database import engine
    raw = engine.raw_connection()
    try:
        assert marker.decode() not in "\n".join(raw.iterdump())
    finally:
        raw.close()


# --------------------------------------------------------- web protections
def test_security_headers_on_every_response(client):
    for r in (client.get("/api/health"), client.get("/api/auth/me"), client.post("/api/auth/logout")):
        h = r.headers
        assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"
        assert h["referrer-policy"] == "no-referrer" and h["cache-control"] == "no-store"
        assert "frame-ancestors 'none'" in h["content-security-policy"] and "default-src 'none'" in h["content-security-policy"]
        assert "camera=()" in h["permissions-policy"] and h["x-request-id"]


def test_hsts_only_over_secure_cookies(make_client):
    assert "strict-transport-security" not in make_client().get("/api/health").headers
    assert "max-age" in make_client(cookie_secure=True).get("/api/health").headers["strict-transport-security"]


def test_csrf_header_and_origin_are_enforced(client):
    register(client)
    pid = default_profile(client)
    no_header = client.post("/api/profiles", json={"name": "X"}, headers={"X-Requested-With": ""})
    assert no_header.status_code == 403
    assert client.post("/api/profiles", json={"name": "X"}, headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.post("/api/profiles", json={"name": "X"}, headers={"Origin": "http://localhost:5173"}).status_code == 201
    assert client.delete(f"/api/profiles/{pid}", headers={"X-Requested-With": ""}).status_code == 403
    assert client.get("/api/profiles", headers={"X-Requested-With": ""}).status_code == 200  # safe methods need no header


def test_cors_allows_only_configured_origin_and_never_wildcard(client):
    ok = client.options("/api/profiles", headers={"Origin": "http://localhost:5173",
                                                  "Access-Control-Request-Method": "POST"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert ok.headers.get("access-control-allow-credentials") == "true"
    bad = client.options("/api/profiles", headers={"Origin": "https://evil.example",
                                                   "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in bad.headers


def test_validation_errors_do_not_echo_secrets(client):
    r = client.post("/api/auth/login", json={"email": "a@b.co", "password": "Sup3r-secret-value", "extra": "x"})
    assert r.status_code == 422 and "Sup3r-secret-value" not in r.text


def test_server_errors_hide_internals(make_client, monkeypatch):
    from fastapi.testclient import TestClient
    from conftest import HEADERS
    c = make_client()
    register(c)
    c = TestClient(c.app, headers=HEADERS, raise_server_exceptions=False, cookies=c.cookies)
    import app.routers.records as rec

    def boom(*a, **k):
        raise RuntimeError("secret internal path /srv/app/key.pem")
    monkeypatch.setattr(rec, "analyze_document", boom)
    r = c.post("/api/demo")
    assert r.status_code == 500 and "secret" not in r.text and "key.pem" not in r.text and r.json()["request_id"]


def test_api_docs_disabled_in_production(make_client):
    prod = make_client(env="production", cookie_secure=True, cors_origins=("https://app.example.com",))
    assert prod.get("/api/docs").status_code == 404 and prod.get("/api/openapi.json").status_code == 404
    assert make_client().get("/api/openapi.json").status_code == 200


def test_sql_injection_strings_are_just_data(client):
    r = client.post("/api/auth/login", json={"email": "' OR 1=1 --", "password": "x' OR '1'='1"})
    assert r.status_code == 401
    register(client)
    pid = default_profile(client)
    assert client.get("/api/records", params={"profile_id": "' OR 1=1 --"}).status_code == 404
    assert client.get(f"/api/records/{pid}' OR '1'='1").status_code == 404


# ------------------------------------------------------------ rate limits
def test_login_rate_limit(make_client):
    c = make_client(limit_login=(3, 60))
    for _ in range(3):
        c.post("/api/auth/login", json={"email": "a@b.co", "password": "x"})
    r = c.post("/api/auth/login", json={"email": "a@b.co", "password": "x"})
    assert r.status_code == 429 and int(r.headers["retry-after"]) >= 1


def test_register_rate_limit(make_client):
    c = make_client(limit_register=(2, 600))
    for i in range(2):
        register(c, f"user{i}@example.com")
        c.post("/api/auth/logout")
    r = c.post("/api/auth/register", json={"email": "user9@example.com", "password": GOOD_PASSWORD})
    assert r.status_code == 429


def test_upload_rate_limit_protects_ai_budget(make_client):
    c = make_client(limit_upload_minute=(2, 60))
    register(c)
    pid = default_profile(c)
    codes = [upload(c, pid, data=PNG + bytes([i]) * 30).status_code for i in range(4)]
    assert codes[:2] == [201, 201] and codes[2:] == [429, 429]
    assert c.fake.extract_calls == 2                                  # the AI was never reached


def test_global_rate_limit(make_client):
    c = make_client(limit_global=(5, 60))
    codes = [c.get("/api/health").status_code for _ in range(8)]
    assert codes[:5] == [200] * 5 and set(codes[5:]) == {429}


def test_registration_can_be_closed(make_client):
    c = make_client(registration_open=False)
    assert c.post("/api/auth/register", json={"email": "a@b.co", "password": GOOD_PASSWORD}).status_code == 403
    assert c.get("/api/meta").json()["registration_open"] is False


def test_audit_log_records_events_without_health_data(client):
    register(client)
    upload(client, default_profile(client))
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"email": "alice@example.com", "password": "wrong-password-1"})
    from app.database import SessionLocal
    from app.models import AuditLog
    with SessionLocal() as db:
        events = [a.event for a in db.query(AuditLog)]
        ips = {a.ip for a in db.query(AuditLog)}
    assert {"register", "upload", "login_failed"} <= set(events)
    assert ips and not any(ip.count(".") == 3 and not ip.endswith(".0") for ip in ips)   # IPv4 addresses are truncated


# ----------------------------------------------- body-size middleware (direct)
def _drive(limit, chunks, chunk=10_000, headers=None):
    """Run BodySizeLimit with a fake ASGI app and a body that never ends."""
    import asyncio
    from app.main import BodySizeLimit

    state = {"delivered": 0, "inner_finished": False, "status": None}

    async def inner(scope, receive, send):
        while True:
            msg = await receive()
            if not msg.get("more_body"):
                break
        state["inner_finished"] = True
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    async def receive():
        if state["delivered"] >= chunks:
            return {"type": "http.request", "body": b"", "more_body": False}
        state["delivered"] += 1
        return {"type": "http.request", "body": b"x" * chunk, "more_body": True}

    async def send(msg):
        if msg["type"] == "http.response.start":
            state["status"] = msg["status"]

    scope = {"type": "http", "headers": headers or [(b"content-type", b"application/json")]}
    asyncio.run(BodySizeLimit(inner, upload_limit=limit, json_limit=limit)(scope, receive, send))
    return state


def test_body_limit_stops_reading_an_endless_chunked_body():
    s = _drive(limit=100_000, chunks=100_000)          # would be ~1 GB if it were read
    assert s["status"] == 413 and not s["inner_finished"]
    assert s["delivered"] * 10_000 <= 100_000 + 10_000  # aborted right after crossing the limit


def test_body_limit_rejects_a_declared_oversize_without_reading_anything():
    s = _drive(limit=100_000, chunks=5, headers=[(b"content-length", b"999999999"),
                                                  (b"content-type", b"application/json")])
    assert s["status"] == 413 and s["delivered"] == 0 and not s["inner_finished"]


def test_body_limit_lets_normal_requests_through():
    s = _drive(limit=100_000, chunks=5)
    assert s["status"] == 200 and s["inner_finished"]
