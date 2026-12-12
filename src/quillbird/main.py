"""FastAPI application."""

import logging
import mimetypes
import re
import secrets
import threading
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, SecretStr

from . import __version__
from .audit import AuditLog
from .auth import (
    DUMMY_HASH,
    RateLimiter,
    generate_totp_secret,
    hash_password,
    otpauth_uri,
    password_problem,
    qr_svg,
    verify_password,
    verify_totp,
)
from .config import Settings, get_settings
from .crypto import DecryptionError, Keyring, load_master_key
from .db import Database, SessionStore, UserStore, VisitStore, now_iso
from .llm import NoteGenerationError, NoteGenerator
from .runtime import Providers, SettingsStore
from .templates import DEFAULT_TEMPLATE, TEMPLATES, build_user_prompt
from .transcription import Transcriber, TranscriptionError

log = logging.getLogger("quillbird")
mimetypes.add_type("application/manifest+json", ".webmanifest")
STATIC_DIR = Path(__file__).parent / "static"
SESSION_COOKIE = "qb_session"
USERNAME_RE = re.compile(r"^[A-Za-z0-9._@-]{3,50}$")
MAX_TEXT = 500_000
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
EXTENSION_ORIGINS = ("chrome-extension://",)
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; "
    "media-src 'self' blob:; connect-src 'self'; font-src 'self'; object-src 'none'; "
    "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)


# ---------- Request bodies ----------


class SetupBody(BaseModel):
    setup_code: str = Field(max_length=40)
    username: str = Field(max_length=50)
    password: str = Field(max_length=256)


class LoginBody(BaseModel):
    username: str = Field(max_length=50)
    password: str = Field(max_length=256)
    totp: str = Field("", max_length=12)
    # The browser extension asks for its session token in the response instead of a cookie,
    # and sends it back in an Authorization: Bearer header.
    token: bool = False


class PasswordBody(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str = Field(max_length=256)


class TotpEnableBody(BaseModel):
    secret: str = Field(min_length=16, max_length=64)
    code: str = Field(max_length=12)


class PasswordOnlyBody(BaseModel):
    password: str = Field(max_length=256)


class NewUserBody(BaseModel):
    username: str = Field(max_length=50)
    role: Literal["admin", "clinician"] = "clinician"


class UserUpdateBody(BaseModel):
    role: Literal["admin", "clinician"] | None = None
    active: bool | None = None
    reset_password: bool = False
    reset_2fa: bool = False
    unlock: bool = False


class VisitCreate(BaseModel):
    label: str = Field("", max_length=200)
    template: str = DEFAULT_TEMPLATE
    transcript: str = Field("", max_length=MAX_TEXT)


class VisitUpdate(BaseModel):
    label: str | None = Field(None, max_length=200)
    template: str | None = None
    transcript: str | None = Field(None, max_length=MAX_TEXT)
    note: str | None = Field(None, max_length=MAX_TEXT)


class AISettingsBody(BaseModel):
    llm_provider: Literal["anthropic", "ollama"]
    anthropic_model: str = Field("", max_length=100)
    # None: keep the stored key. "": remove it.
    anthropic_api_key: str | None = Field(None, max_length=500)
    ollama_base_url: str = Field("", max_length=300)
    ollama_model: str = Field("", max_length=100)


class GenerateRequest(BaseModel):
    template: str | None = None
    instructions: str = Field("", max_length=4000)


def _setup_code() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I
    return "-".join("".join(secrets.choice(alphabet) for _ in range(4)) for _ in range(3))


def create_app(
    settings: Settings | None = None,
    transcriber: Transcriber | None = None,
    generator: NoteGenerator | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    env_key = settings.encryption_key.get_secret_value() if settings.encryption_key else None
    keys = Keyring(load_master_key(env_key, settings.resolved_key_file))
    db = Database(settings.db_path)
    visits = VisitStore(db, keys.field)
    users = UserStore(db, keys.field)
    sessions = SessionStore(
        db, settings.session_idle_minutes * 60, settings.session_max_hours * 3600
    )
    audit = AuditLog(db, keys.audit_key)
    providers = Providers(settings, SettingsStore(db, keys.field), transcriber, generator)
    ip_limiter = RateLimiter(limit=20, window_seconds=600)
    password_limiter = RateLimiter(limit=10, window_seconds=600)
    setup_lock = threading.Lock()
    state: dict[str, str | None] = {"setup_code": _setup_code() if users.count() == 0 else None}

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        sessions.purge_expired()
        purged = visits.purge_older_than(settings.retention_days)
        if purged:
            log.info(
                "Retention: purged %d visit(s) older than %d days", purged, settings.retention_days
            )
            audit.record(
                "retention.purge",
                detail=f"{purged} visit(s) older than {settings.retention_days} days",
            )
        if state["setup_code"]:
            log.warning(
                "\n\n  QuillBird has no accounts yet. Open it in your browser and create the\n"
                "  first administrator with this one-time setup code:  %s\n",
                state["setup_code"],
            )
        if not settings.tls_certfile and settings.host not in ("127.0.0.1", "localhost", "::1"):
            log.warning(
                "Listening on %s without HTTPS. Put a TLS proxy in front (docs/HIPAA.md) or set "
                "QUILLBIRD_TLS_CERTFILE and QUILLBIRD_TLS_KEYFILE.",
                settings.host,
            )
        yield

    app = FastAPI(
        title="QuillBird",
        version=__version__,
        lifespan=lifespan,
        docs_url="/docs" if settings.enable_api_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.enable_api_docs else None,
    )

    # Exposed for tests and operational tooling.
    app.state.setup_state, app.state.db, app.state.audit = state, db, audit
    app.state.providers = providers

    # ---------- Middleware: CSRF check and security headers ----------

    @app.middleware("http")
    async def security_middleware(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        path = request.url.path
        if request.method not in SAFE_METHODS and path.startswith("/api/"):
            origin = request.headers.get("origin")
            # The extension's requests carry no cookie (only a bearer token), so a different
            # origin can't be used to ride on a signed-in browser session.
            from_extension = (
                origin is not None
                and origin.startswith(EXTENSION_ORIGINS)
                and SESSION_COOKIE not in request.cookies
            )
            if (
                origin
                and urlsplit(origin).netloc != request.headers.get("host")
                and not from_extension
            ):
                return JSONResponse({"detail": "Cross-site request blocked."}, status_code=403)
        response = await call_next(request)
        h = response.headers
        if not (settings.enable_api_docs and path in ("/docs", "/openapi.json")):
            h["Content-Security-Policy"] = CSP
        h["X-Content-Type-Options"] = "nosniff"
        h["X-Frame-Options"] = "DENY"
        h["Referrer-Policy"] = "no-referrer"
        h["Permissions-Policy"] = "microphone=(self), camera=(), geolocation=(), payment=(), usb=()"
        h["Cross-Origin-Opener-Policy"] = "same-origin"
        h["Cross-Origin-Resource-Policy"] = "same-origin"
        if path.startswith("/api/") or path == "/":
            h["Cache-Control"] = "no-store"
        if request.url.scheme == "https":
            h["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        return response

    @app.exception_handler(DecryptionError)
    async def decryption_failed(_: Request, exc: DecryptionError) -> JSONResponse:
        log.error("%s", exc)
        return JSONResponse({"detail": "Stored data could not be decrypted."}, status_code=500)

    # ---------- Helpers ----------

    def ip_of(request: Request) -> str:
        return request.client.host if request.client else ""

    def public_user(u: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": u["id"],
            "username": u["username"],
            "role": u["role"],
            "active": bool(u["active"]),
            "totp_enabled": bool(u["totp_secret"]),
            "must_change_password": bool(u["must_change_password"]),
            "must_enroll_2fa": settings.require_2fa and not u["totp_secret"],
            "locked": u["locked_until"] > time.time(),
            "created_at": u["created_at"],
            "last_login_at": u["last_login_at"],
        }

    def start_session(
        request: Request, response: Response, user: dict[str, Any], cookie: bool = True
    ) -> str:
        token = sessions.create(user["id"], ip_of(request), request.headers.get("user-agent", ""))
        if not cookie:
            return token
        response.set_cookie(
            SESSION_COOKIE,
            token,
            max_age=settings.session_max_hours * 3600,
            httponly=True,
            secure=request.url.scheme == "https",
            samesite="strict",
            path="/",
        )
        return token

    def request_token(request: Request) -> str | None:
        auth = request.headers.get("authorization", "")
        if auth[:7].lower() == "bearer ":
            return auth[7:].strip() or None
        return request.cookies.get(SESSION_COOKIE)

    def session_user(request: Request) -> dict[str, Any] | None:
        token = request_token(request)
        if not token:
            return None
        uid = sessions.validate(token)
        user = users.get(uid) if uid else None
        if not user or not user["active"]:
            return None
        request.state.session_token = token
        return user

    def current_user(request: Request) -> dict[str, Any]:
        user = session_user(request)
        if not user:
            raise HTTPException(401, "Please sign in.")
        return user

    def phi_user(
        request: Request, user: Annotated[dict[str, Any], Depends(current_user)]
    ) -> dict[str, Any]:
        if user["must_change_password"]:
            raise HTTPException(
                403, {"message": "Choose a new password first.", "code": "password_change_required"}
            )
        if settings.require_2fa and not user["totp_secret"]:
            raise HTTPException(
                403, {"message": "Set up two-factor authentication first.", "code": "2fa_required"}
            )
        return user

    def admin_user(user: Annotated[dict[str, Any], Depends(phi_user)]) -> dict[str, Any]:
        if user["role"] != "admin":
            raise HTTPException(403, "Administrators only.")
        return user

    User = Annotated[dict[str, Any], Depends(current_user)]
    PhiUser = Annotated[dict[str, Any], Depends(phi_user)]
    Admin = Annotated[dict[str, Any], Depends(admin_user)]

    def get_visit_or_404(vid: str, user: dict[str, Any]) -> dict[str, Any]:
        visit = visits.get(vid, user["id"])
        if not visit:
            raise HTTPException(404, "Visit not found")
        return visit

    def check_template(tid: str) -> None:
        if tid not in TEMPLATES:
            raise HTTPException(422, f"Unknown template '{tid}'")

    # ---------- Public ----------

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/auth/status")
    def auth_status(request: Request) -> dict[str, Any]:
        user = session_user(request)
        return {
            "setup_required": users.count() == 0,
            "user": public_user(user) if user else None,
            "session_idle_minutes": settings.session_idle_minutes,
        }

    @app.post("/api/auth/setup")
    def setup(body: SetupBody, request: Request, response: Response) -> dict[str, Any]:
        ip = ip_of(request)
        if not ip_limiter.hit(ip):
            raise HTTPException(429, "Too many attempts. Wait a few minutes and try again.")
        with setup_lock:
            if users.count() > 0 or not state["setup_code"]:
                raise HTTPException(409, "QuillBird is already set up. Sign in instead.")
            code = body.setup_code.strip().upper()
            if not secrets.compare_digest(code.encode(), state["setup_code"].encode()):
                audit.record(
                    "setup",
                    username=body.username,
                    outcome="failure",
                    ip=ip,
                    detail="wrong setup code",
                )
                raise HTTPException(403, "Wrong setup code. It's printed in the server log.")
            if not USERNAME_RE.match(body.username):
                raise HTTPException(422, "Usernames are 3-50 letters, numbers, dots, dashes or @.")
            problem = password_problem(body.password, body.username)
            if problem:
                raise HTTPException(422, problem)
            user = users.create(
                body.username, hash_password(body.password), "admin", must_change=False
            )
            adopted = visits.adopt_orphans(user["id"])
            state["setup_code"] = None
            users.update(user["id"], last_login_at=now_iso())
        audit.record(
            "setup",
            user=user,
            ip=ip,
            detail=f"first administrator created; {adopted} visit(s) adopted",
        )
        start_session(request, response, user)
        return {"user": public_user(users.get(user["id"]) or user)}

    @app.post("/api/auth/login", response_model=None)
    def login(
        body: LoginBody, request: Request, response: Response
    ) -> dict[str, Any] | JSONResponse:
        ip, now = ip_of(request), time.time()
        if not ip_limiter.hit(ip):
            audit.record(
                "login", username=body.username, outcome="blocked", ip=ip, detail="IP rate limit"
            )
            raise HTTPException(429, "Too many sign-in attempts. Wait a few minutes and try again.")
        user = users.get_with_hash(body.username)
        if not user:
            verify_password(body.password, DUMMY_HASH)  # same timing as a real check
            audit.record(
                "login", username=body.username, outcome="failure", ip=ip, detail="unknown user"
            )
            raise HTTPException(401, "Incorrect username or password.")
        if user["locked_until"] > now:
            minutes = max(1, round((user["locked_until"] - now) / 60))
            audit.record("login", user=user, outcome="blocked", ip=ip, detail="account locked")
            raise HTTPException(429, f"Too many failed attempts. Try again in {minutes} minute(s).")

        def fail(reason: str, totp_required: bool = False) -> JSONResponse:
            failed = user["failed_logins"] + 1
            locked = (
                now + settings.lockout_minutes * 60 if failed >= settings.max_failed_logins else 0
            )
            users.update(user["id"], failed_logins=0 if locked else failed, locked_until=locked)
            audit.record(
                "login",
                user=user,
                outcome="failure",
                ip=ip,
                detail=reason + ("; account locked" if locked else ""),
            )
            msg = (
                "That code didn't work. Check your authenticator app."
                if totp_required
                else "Incorrect username or password."
            )
            return JSONResponse({"detail": msg, "totp_required": totp_required}, status_code=401)

        if not verify_password(body.password, user["password_hash"]):
            return fail("wrong password")
        if not user["active"]:
            audit.record("login", user=user, outcome="failure", ip=ip, detail="account disabled")
            raise HTTPException(403, "This account is disabled. Ask an administrator.")
        if user["totp_secret"]:
            if not body.totp.strip():
                return JSONResponse(
                    {
                        "detail": "Enter the 6-digit code from your authenticator app.",
                        "totp_required": True,
                    },
                    status_code=401,
                )
            step = verify_totp(user["totp_secret"], body.totp, user["totp_last_step"])
            if step is None:
                return fail("wrong 2FA code", totp_required=True)
            users.update(user["id"], totp_last_step=step)
        users.update(user["id"], failed_logins=0, locked_until=0, last_login_at=now_iso())
        token = start_session(request, response, user, cookie=not body.token)
        audit.record("login", user=user, ip=ip, detail="browser extension" if body.token else "")
        result: dict[str, Any] = {"user": public_user(users.get(user["id"]) or user)}
        if body.token:
            result["token"] = token
        return result

    @app.post("/api/auth/logout", status_code=204)
    def logout(request: Request, response: Response) -> None:
        user = session_user(request)
        token = request_token(request)
        if token:
            sessions.delete(token)
        response.delete_cookie(SESSION_COOKIE, path="/")
        if user:
            audit.record("logout", user=user, ip=ip_of(request))

    # ---------- Own account ----------

    @app.get("/api/me")
    def me(user: User) -> dict[str, Any]:
        return public_user(user)

    @app.post("/api/me/password", status_code=204)
    def change_password(body: PasswordBody, request: Request, user: User) -> None:
        ip = ip_of(request)
        if not password_limiter.hit(f"user:{user['id']}"):
            raise HTTPException(429, "Too many attempts. Wait a few minutes and try again.")
        if not verify_password(body.current_password, users.password_hash(user["id"])):
            audit.record(
                "password.change",
                user=user,
                outcome="failure",
                ip=ip,
                detail="wrong current password",
            )
            raise HTTPException(403, "Your current password is incorrect.")
        if body.new_password == body.current_password:
            raise HTTPException(422, "Choose a password you haven't just used.")
        problem = password_problem(body.new_password, user["username"])
        if problem:
            raise HTTPException(422, problem)
        users.update(
            user["id"], password_hash=hash_password(body.new_password), must_change_password=0
        )
        sessions.delete_for_user(
            user["id"], except_token=getattr(request.state, "session_token", None)
        )
        audit.record("password.change", user=user, ip=ip, detail="other sessions signed out")

    @app.post("/api/me/2fa/setup")
    def totp_setup(user: User) -> dict[str, str]:
        secret = generate_totp_secret()
        uri = otpauth_uri(secret, user["username"])
        return {"secret": secret, "uri": uri, "qr_svg": qr_svg(uri)}

    @app.post("/api/me/2fa/enable", status_code=204)
    def totp_enable(body: TotpEnableBody, request: Request, user: User) -> None:
        if not re.fullmatch(r"[A-Z2-7]{16,64}", body.secret):
            raise HTTPException(422, "Invalid secret.")
        step = verify_totp(body.secret, body.code)
        if step is None:
            raise HTTPException(
                422, "That code didn't match. Make sure your phone's clock is correct."
            )
        users.update(user["id"], totp_secret=body.secret, totp_last_step=step)
        audit.record("2fa.enable", user=user, ip=ip_of(request))

    @app.post("/api/me/2fa/disable", status_code=204)
    def totp_disable(body: PasswordOnlyBody, request: Request, user: User) -> None:
        if settings.require_2fa:
            raise HTTPException(403, "Two-factor authentication is required on this server.")
        if not password_limiter.hit(f"user:{user['id']}"):
            raise HTTPException(429, "Too many attempts. Wait a few minutes and try again.")
        if not verify_password(body.password, users.password_hash(user["id"])):
            audit.record(
                "2fa.disable",
                user=user,
                outcome="failure",
                ip=ip_of(request),
                detail="wrong password",
            )
            raise HTTPException(403, "Your password is incorrect.")
        users.update(user["id"], totp_secret="", totp_last_step=0)
        audit.record("2fa.disable", user=user, ip=ip_of(request))

    # ---------- App ----------

    @app.get("/api/config")
    def config(user: PhiUser) -> dict[str, Any]:
        return {
            "version": __version__,
            "transcriber": providers.stt.name,
            "llm": providers.llm.name,
            "session_idle_minutes": settings.session_idle_minutes,
            "require_2fa": settings.require_2fa,
        }

    @app.get("/api/templates")
    def list_templates(user: PhiUser) -> list[dict[str, str]]:
        return [t.public() for t in TEMPLATES.values()]

    @app.get("/api/visits")
    def list_visits(request: Request, user: PhiUser) -> list[dict[str, Any]]:
        audit.record("visit.list", user=user, ip=ip_of(request))
        return visits.list(user["id"])

    @app.post("/api/visits", status_code=201)
    def create_visit(body: VisitCreate, request: Request, user: PhiUser) -> dict[str, Any]:
        check_template(body.template)
        visit = visits.create(user["id"], **body.model_dump())
        audit.record("visit.create", user=user, target=visit["id"], ip=ip_of(request))
        return visit

    @app.get("/api/visits/{vid}")
    def get_visit(vid: str, request: Request, user: PhiUser) -> dict[str, Any]:
        visit = get_visit_or_404(vid, user)
        audit.record("visit.view", user=user, target=vid, ip=ip_of(request))
        return visit

    @app.patch("/api/visits/{vid}")
    def update_visit(
        vid: str, body: VisitUpdate, request: Request, user: PhiUser
    ) -> dict[str, Any]:
        get_visit_or_404(vid, user)
        if body.template is not None:
            check_template(body.template)
        changed = [k for k, v in body.model_dump().items() if v is not None]
        visit = visits.update(vid, user["id"], **body.model_dump()) or {}
        audit.record(
            "visit.update", user=user, target=vid, ip=ip_of(request), detail=",".join(changed)
        )
        return visit

    @app.delete("/api/visits/{vid}", status_code=204)
    def delete_visit(vid: str, request: Request, user: PhiUser) -> None:
        if not visits.delete(vid, user["id"]):
            raise HTTPException(404, "Visit not found")
        audit.record("visit.delete", user=user, target=vid, ip=ip_of(request))

    @app.post("/api/visits/{vid}/transcribe")
    def transcribe(
        vid: str, audio: Annotated[UploadFile, File()], request: Request, user: PhiUser
    ) -> dict[str, Any]:
        visit = get_visit_or_404(vid, user)
        data = audio.file.read(settings.max_upload_mb * 1024 * 1024 + 1)
        if len(data) > settings.max_upload_mb * 1024 * 1024:
            raise HTTPException(413, f"Audio exceeds {settings.max_upload_mb} MB")
        if not data:
            raise HTTPException(422, "Empty audio upload")
        try:
            text = providers.stt.transcribe(data, audio.filename or "audio.webm")
        except TranscriptionError as e:
            audit.record(
                "visit.transcribe", user=user, target=vid, outcome="failure", ip=ip_of(request)
            )
            raise HTTPException(503, str(e)) from e
        finally:
            del data  # drop the audio from memory as soon as possible
        transcript = f"{visit['transcript']}\n{text}".strip() if visit["transcript"] else text
        audit.record(
            "visit.transcribe",
            user=user,
            target=vid,
            ip=ip_of(request),
            detail=f"via {providers.stt.name}",
        )
        return visits.update(vid, user["id"], transcript=transcript) or {}

    @app.post("/api/visits/{vid}/generate")
    def generate(
        vid: str, body: GenerateRequest, request: Request, user: PhiUser
    ) -> dict[str, Any]:
        visit = get_visit_or_404(vid, user)
        template_id = body.template or visit["template"]
        check_template(template_id)
        if not visit["transcript"].strip():
            raise HTTPException(422, "This visit has no transcript yet")
        prompt = build_user_prompt(TEMPLATES[template_id], visit["transcript"], body.instructions)
        try:
            note = providers.llm.generate(prompt)
        except NoteGenerationError as e:
            audit.record(
                "visit.generate", user=user, target=vid, outcome="failure", ip=ip_of(request)
            )
            raise HTTPException(502, str(e)) from e
        audit.record(
            "visit.generate",
            user=user,
            target=vid,
            ip=ip_of(request),
            detail=f"{template_id} via {providers.llm.name}",
        )
        return visits.update(vid, user["id"], note=note, template=template_id) or {}

    # ---------- Administration ----------

    @app.get("/api/admin/ai")
    def admin_get_ai(admin: Admin) -> dict[str, Any]:
        return providers.public()

    @app.put("/api/admin/ai")
    def admin_set_ai(body: AISettingsBody, request: Request, admin: Admin) -> dict[str, Any]:
        url = body.ollama_base_url.strip()
        if url and not url.startswith(("http://", "https://")):
            raise HTTPException(422, "The Ollama address must start with http:// or https://")
        values: dict[str, Any] = {
            "llm_provider": body.llm_provider,
            "anthropic_model": body.anthropic_model.strip() or None,
            "ollama_base_url": url or None,
            "ollama_model": body.ollama_model.strip() or None,
        }
        changed = ["provider"]
        if body.anthropic_api_key is not None:
            key = body.anthropic_api_key.strip()
            values["anthropic_api_key"] = SecretStr(key) if key else None
            changed.append("api_key_set" if key else "api_key_removed")
        providers.store.save(values)
        providers.reload()
        audit.record(
            "settings.ai",
            user=admin,
            ip=ip_of(request),
            detail=f"{body.llm_provider}; " + ",".join(changed),
        )
        return providers.public()

    @app.post("/api/admin/ai/test")
    def admin_test_ai(admin: Admin) -> dict[str, str]:
        check = getattr(providers.llm, "check", None)
        if check is None:
            return {"message": f"Using {providers.llm.name}."}
        try:
            return {"message": check()}
        except NoteGenerationError as e:
            raise HTTPException(502, str(e)) from e

    @app.get("/api/admin/users")
    def admin_list_users(admin: Admin) -> list[dict[str, Any]]:
        return [public_user(u) for u in users.list()]

    @app.post("/api/admin/users", status_code=201)
    def admin_create_user(body: NewUserBody, request: Request, admin: Admin) -> dict[str, Any]:
        if not USERNAME_RE.match(body.username):
            raise HTTPException(422, "Usernames are 3-50 letters, numbers, dots, dashes or @.")
        if users.get_with_hash(body.username):
            raise HTTPException(409, "That username is taken.")
        temp = secrets.token_urlsafe(12)
        user = users.create(body.username, hash_password(temp), body.role, must_change=True)
        audit.record(
            "user.create",
            user=admin,
            target=f"user:{user['id']}",
            ip=ip_of(request),
            detail=f"{body.username} as {body.role}",
        )
        return {"user": public_user(user), "temporary_password": temp}

    @app.patch("/api/admin/users/{uid}")
    def admin_update_user(
        uid: int, body: UserUpdateBody, request: Request, admin: Admin
    ) -> dict[str, Any]:
        target = users.get(uid)
        if not target:
            raise HTTPException(404, "User not found")
        is_self = uid == admin["id"]
        demoting = body.role == "clinician" and target["role"] == "admin"
        disabling = body.active is False and target["active"]
        if is_self and (demoting or disabling):
            raise HTTPException(400, "You can't remove your own administrator access.")
        if (
            demoting or (disabling and target["role"] == "admin")
        ) and users.active_admin_count() <= 1:
            raise HTTPException(400, "QuillBird needs at least one active administrator.")
        result: dict[str, Any] = {}
        actions: list[str] = []
        if body.role is not None and body.role != target["role"]:
            users.update(uid, role=body.role)
            actions.append(f"role={body.role}")
        if body.active is not None and bool(body.active) != bool(target["active"]):
            users.update(uid, active=int(body.active))
            actions.append("enabled" if body.active else "disabled")
        if body.unlock:
            users.update(uid, failed_logins=0, locked_until=0)
            actions.append("unlocked")
        if body.reset_2fa:
            users.update(uid, totp_secret="", totp_last_step=0)
            actions.append("2fa reset")
        if body.reset_password:
            temp = secrets.token_urlsafe(12)
            users.update(uid, password_hash=hash_password(temp), must_change_password=1)
            result["temporary_password"] = temp
            actions.append("password reset")
        if disabling or body.reset_password or body.reset_2fa:
            sessions.delete_for_user(uid)
        if actions:
            audit.record(
                "user.update",
                user=admin,
                target=f"user:{uid}",
                ip=ip_of(request),
                detail=f"{target['username']}: {', '.join(actions)}",
            )
        result["user"] = public_user(users.get(uid) or target)
        return result

    @app.get("/api/admin/audit")
    def admin_audit(
        admin: Admin, limit: int = 200, before_id: int | None = None
    ) -> list[dict[str, Any]]:
        return audit.entries(limit=max(1, min(limit, 1000)), before_id=before_id)

    @app.get("/api/admin/audit/verify")
    def admin_audit_verify(request: Request, admin: Admin) -> dict[str, Any]:
        result = audit.verify()
        audit.record(
            "audit.verify",
            user=admin,
            ip=ip_of(request),
            outcome="success" if result["ok"] else "failure",
        )
        return result

    @app.get("/api/admin/audit/export")
    def admin_audit_export(request: Request, admin: Admin) -> PlainTextResponse:
        audit.record("audit.export", user=admin, ip=ip_of(request))
        return PlainTextResponse(
            audit.export_csv(),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="quillbird-audit-log.csv"'},
        )

    # ---------- Static UI ----------

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app
