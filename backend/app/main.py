"""Application factory: wires settings, security middleware and routers."""
from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.responses import Response

from .config import APP_VERSION, Settings, get_settings
from .database import init_db
from .deps import client_ip
from .routers import auth, profiles, records
from .security import RateLimiter, Vault
from .services.extraction import Extractor, build_extractor
from .services.translate import Translator, seed_sample_translations

log = logging.getLogger("medimitra")
_UNSET = object()
CSRF_HEADER = "x-requested-with"
CSRF_VALUE = "MediMitra"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


class _TooLarge(Exception):
    pass


class BodySizeLimit:
    """Pure ASGI middleware: refuses oversized bodies by header *and* by counting the
    bytes actually received, so a lying or chunked request cannot exhaust memory."""

    def __init__(self, app, upload_limit: int, json_limit: int = 256 * 1024) -> None:
        self.app, self.upload_limit, self.json_limit = app, upload_limit, json_limit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = {k.lower(): v for k, v in scope["headers"]}
        multipart = headers.get(b"content-type", b"").startswith(b"multipart/")
        limit = self.upload_limit + 64 * 1024 if multipart else self.json_limit
        declared = headers.get(b"content-length", b"")
        started = False

        async def reject():
            body = b'{"detail":"Request body is too large."}'
            await send({"type": "http.response.start", "status": 413,
                        "headers": [(b"content-type", b"application/json"),
                                    (b"content-length", str(len(body)).encode()), (b"connection", b"close")]})
            await send({"type": "http.response.body", "body": body})

        if declared.isdigit() and int(declared) > limit:
            return await reject()
        seen = 0
        exceeded = False
        swallowed = False

        async def limited_receive():
            nonlocal seen, exceeded
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > limit:
                    exceeded = True
                    raise _TooLarge
            return message

        async def tracking_send(message):
            nonlocal started, swallowed
            if exceeded and not swallowed:
                # The framework may turn our abort into a generic 400 while parsing the
                # body. Whatever it tried to answer, the truthful answer is 413.
                swallowed = True
                started = True
                return await reject()
            if swallowed:
                return
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracking_send)
        except _TooLarge:
            if not started:
                await reject()


def create_app(settings: Settings | None = None, extractor: Extractor | None | object = _UNSET) -> FastAPI:
    settings = settings or get_settings()
    docs = not settings.is_production

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_db()
        seeded = seed_sample_translations()
        if seeded:
            log.info("loaded %d ready-made sample translations", seeded)
        log.info("MediMitra %s started (env=%s, ai=%s)", APP_VERSION, settings.env,
                 "on" if settings.ai_configured else "off")
        yield

    app = FastAPI(title="MediMitra API", version=APP_VERSION, lifespan=lifespan,
                  docs_url="/api/docs" if docs else None, redoc_url=None,
                  openapi_url="/api/openapi.json" if docs else None)
    app.state.settings = settings
    app.state.vault = Vault(settings.encryption_keys, settings.jwt_secret)
    app.state.limiter = RateLimiter()
    app.state.extractor = build_extractor(settings) if extractor is _UNSET else extractor
    app.state.translator = Translator(app.state.extractor)

    # ---- middleware (the last one added runs first) -----------------------------
    @app.middleware("http")
    async def csrf_guard(request: Request, call_next):
        """Cookies are SameSite=Strict already; this adds two more layers: a custom
        header that browsers will not send cross-site without a CORS preflight, and an
        Origin check."""
        if request.url.path.startswith("/api/") and request.method not in SAFE_METHODS:
            origin = request.headers.get("origin")
            same_host = origin and origin.split("://", 1)[-1] == request.headers.get("host")
            if request.headers.get(CSRF_HEADER) != CSRF_VALUE or (
                    origin and origin not in settings.cors_origins and not same_host):
                return JSONResponse({"detail": "Request blocked."}, status_code=403)
        return await call_next(request)

    @app.middleware("http")
    async def global_rate_limit(request: Request, call_next):
        if request.url.path.startswith("/api/"):
            wait = app.state.limiter.check(f"global:{client_ip(request)}", *settings.limit_global)
            if wait:
                return JSONResponse({"detail": "Too many requests. Please wait and try again."},
                                    status_code=429, headers={"Retry-After": str(wait)})
        return await call_next(request)

    app.add_middleware(BodySizeLimit, upload_limit=settings.max_upload_bytes)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response: Response = await call_next(request)
        h = response.headers
        h["X-Content-Type-Options"] = "nosniff"
        h["X-Frame-Options"] = "DENY"
        h["Referrer-Policy"] = "no-referrer"
        h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=()"
        h["Cross-Origin-Resource-Policy"] = "same-origin"
        h["Cross-Origin-Opener-Policy"] = "same-origin"
        if request.url.path.startswith("/api/docs") or request.url.path == "/api/openapi.json":
            h["Content-Security-Policy"] = ("default-src 'self' https://cdn.jsdelivr.net; "
                                            "img-src 'self' data: https://fastapi.tiangolo.com; "
                                            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                                            "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; frame-ancestors 'none'")
        elif request.url.path.startswith("/api/"):
            h["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        else:   # the website itself (only when this server also serves it)
            h["Content-Security-Policy"] = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                                            "img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; "
                                            "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
        if request.url.path.startswith("/api/"):
            h["Cache-Control"] = "no-store"
        if settings.cookie_secure:
            h["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        return response

    app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins), allow_credentials=True,
                       allow_methods=["GET", "POST", "PUT", "DELETE"],
                       allow_headers=["Content-Type", "X-Requested-With"], max_age=600)

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        rid = uuid.uuid4().hex[:12]
        request.state.request_id = rid
        start = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        # No query string, headers, cookies or bodies are logged.
        log.info("%s %s -> %s %.0fms rid=%s", request.method, request.url.path, response.status_code,
                 (time.perf_counter() - start) * 1000, rid)
        return response

    # ---- errors that never leak internals -------------------------------------------
    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        fields = []
        for err in exc.errors()[:10]:
            loc = ".".join(str(p) for p in err.get("loc", ()) if p != "body")
            fields.append({"field": loc, "message": str(err.get("msg", "Invalid value")).removeprefix("Value error, ")})
        # the submitted values are deliberately not echoed back (they may contain passwords)
        return JSONResponse({"detail": "Please check the highlighted fields.", "errors": fields}, status_code=422)

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        rid = getattr(request.state, "request_id", "-")
        log.error("unhandled %s on %s rid=%s", type(exc).__name__, request.url.path, rid)
        return JSONResponse({"detail": "Something went wrong on our side.", "request_id": rid}, status_code=500)

    for r in (auth.router, profiles.router, records.router):
        app.include_router(r)
    _serve_website(app, settings)
    return app


def _serve_website(app: FastAPI, settings: Settings) -> None:
    """One server for everything (used for the public demo): API under /api, the built website elsewhere."""
    root = Path(settings.frontend_dist).resolve() if settings.frontend_dist else None
    if not root or not (root / "index.html").is_file():
        return

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def website(path: str):
        if path.startswith("api/") or path == "api":
            return JSONResponse({"detail": "Not found."}, status_code=404)
        target = (root / path).resolve()
        if path and target.is_file() and root in target.parents:       # never leave the website folder
            headers = {"Cache-Control": "public, max-age=31536000, immutable"} if path.startswith("assets/") else {}
            return FileResponse(target, headers=headers)
        return FileResponse(root / "index.html", headers={"Cache-Control": "no-cache"})


app = create_app()
