"""Security primitives: password hashing, session tokens, encryption at rest,
keyed file fingerprints, rate limiting and untrusted-text sanitising.

Only well-known building blocks are used (scrypt, HS256 JWT, Fernet,
HMAC-SHA256) from the standard library, PyJWT and `cryptography`.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
import unicodedata
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from .config import Settings

JWT_ISSUER = "medimitra"
JWT_AUDIENCE = "medimitra-web"

# ------------------------------------------------------------------ passwords

_SCRYPT_R = 8
_SCRYPT_P = 3
_COMMON_PASSWORDS = {
    "password", "password1", "password123", "1234567890", "12345678910",
    "qwertyuiop", "iloveyou123", "admin12345", "welcome123", "letmein123",
    "medimitra", "medimitra123",
}


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=n, r=r, p=p,
        maxmem=256 * 1024 * 1024, dklen=32,
    )


def hash_password(password: str, n: int) -> str:
    salt = secrets.token_bytes(16)
    digest = _scrypt(password, salt, n, _SCRYPT_R, _SCRYPT_P)
    b64 = lambda b: base64.b64encode(b).decode()  # noqa: E731
    return f"scrypt${n}${_SCRYPT_R}${_SCRYPT_P}${b64(salt)}${b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt_b64, digest_b64 = stored.split("$")
        if scheme != "scrypt":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
        actual = _scrypt(password, salt, int(n), int(r), int(p))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


def password_problems(password: str, email: str) -> list[str]:
    problems = []
    if len(password) < 10:
        problems.append("Password must be at least 10 characters.")
    if len(password) > 128:
        problems.append("Password must be at most 128 characters.")
    if password.isdigit() or password.isalpha():
        problems.append("Password must mix letters with numbers or symbols.")
    if password.lower() in _COMMON_PASSWORDS:
        problems.append("That password is too common.")
    local = email.split("@")[0].lower()
    if local and len(local) >= 4 and local in password.lower():
        problems.append("Password must not contain your email name.")
    return problems


# ------------------------------------------------------------------- sessions

def create_session_token(settings: Settings, user_id: str, token_version: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "tv": token_version,
        "iat": now,
        "exp": now + timedelta(hours=settings.session_hours),
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_session_token(settings: Settings, token: str) -> dict[str, Any] | None:
    try:
        return jwt.decode(
            token, settings.jwt_secret, algorithms=["HS256"],
            audience=JWT_AUDIENCE, issuer=JWT_ISSUER,
            options={"require": ["exp", "iat", "sub", "iss", "aud"]},
        )
    except jwt.PyJWTError:
        return None


# ----------------------------------------------------------------- encryption

class Vault:
    """Encrypts health data before it touches the database (Fernet = AES-128-CBC
    + HMAC-SHA256). Several keys can be configured so keys can be rotated:
    the first key encrypts, all keys can decrypt."""

    def __init__(self, keys: tuple[str, ...], mac_secret: str) -> None:
        self._fernet = MultiFernet([Fernet(k.encode()) for k in keys])
        # Separate key for file fingerprints, derived so it is never the same
        # as the encryption key.
        self._mac_key = hashlib.sha256(b"mac|" + mac_secret.encode()).digest()

    def encrypt_json(self, data: Any) -> str:
        raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
        return self._fernet.encrypt(raw).decode()

    def decrypt_json(self, token: str) -> Any:
        try:
            return json.loads(self._fernet.decrypt(token.encode()))
        except InvalidToken as exc:  # wrong key or tampered data
            raise ValueError("stored data could not be decrypted") from exc

    def file_mac(self, user_id: str, profile_id: str, kind: str, content: bytes) -> str:
        """Keyed fingerprint used for de-duplication. A plain SHA-256 would let
        anyone who can read the database test whether a known document is stored."""
        h = hmac.new(self._mac_key, digestmod=hashlib.sha256)
        h.update(f"{user_id}|{profile_id}|{kind}|".encode())
        h.update(content)
        return h.hexdigest()


# --------------------------------------------------------------- rate limiter

class RateLimiter:
    """Sliding-window limiter, in memory. Good for a single process; behind
    several workers use a shared store (Redis) — see SECURITY.md."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window: int) -> int:
        """Return 0 if allowed, else the seconds to wait."""
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] >= window:
                q.popleft()
            if len(q) >= limit:
                return max(1, int(window - (now - q[0])) + 1)
            q.append(now)
            if len(self._hits) > 20000:  # cap memory under key-spraying
                self._prune(now, window)
            return 0

    def _prune(self, now: float, window: int) -> None:
        for k in [k for k, q in self._hits.items() if not q or now - q[-1] >= window]:
            del self._hits[k]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


# ---------------------------------------------------------------- sanitising

_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]")
_WS = re.compile(r"\s+")


def clean_text(value: Any, max_len: int = 200) -> str:
    """Make untrusted text (from a document or the AI) safe to store and show:
    normalise unicode, drop control / bidi-override characters, collapse
    whitespace and cap the length."""
    if value is None:
        return ""
    text = unicodedata.normalize("NFC", str(value))
    text = _CONTROL.sub(" ", text)
    text = _WS.sub(" ", text).strip()
    return text[:max_len]


def truncate_ip(ip: str | None) -> str:
    """Keep audit logs useful without storing a full address."""
    if not ip:
        return ""
    if ":" in ip:
        return ":".join(ip.split(":")[:3]) + "::"
    parts = ip.split(".")
    return ".".join(parts[:3] + ["0"]) if len(parts) == 4 else ip[:15]
