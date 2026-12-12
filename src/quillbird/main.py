"""FastAPI application."""

from __future__ import annotations

import logging
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__
from .config import Settings, get_settings
from .db import VisitStore
from .llm import NoteGenerationError, NoteGenerator, make_generator
from .templates import TEMPLATES, build_user_prompt
from .transcription import Transcriber, TranscriptionError, make_transcriber

log = logging.getLogger("quillbird")
STATIC_DIR = Path(__file__).parent / "static"


class VisitCreate(BaseModel):
    label: str = Field("", max_length=200)
    template: str = "soap"
    transcript: str = ""


class VisitUpdate(BaseModel):
    label: str | None = Field(None, max_length=200)
    template: str | None = None
    transcript: str | None = None
    note: str | None = None


class GenerateRequest(BaseModel):
    template: str | None = None
    instructions: str = Field("", max_length=4000)


def create_app(
    settings: Settings | None = None,
    transcriber: Transcriber | None = None,
    generator: NoteGenerator | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    store = VisitStore(settings.db_path)
    stt = transcriber or make_transcriber(settings)
    llm = generator or make_generator(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        purged = store.purge_older_than(settings.retention_days)
        if purged:
            log.info(
                "Retention: purged %d visit(s) older than %d days",
                purged,
                settings.retention_days,
            )
        yield

    app = FastAPI(title="Quillbird", version=__version__, lifespan=lifespan)

    def require_token(authorization: Annotated[str | None, Header()] = None) -> None:
        if not settings.api_token:
            return
        expected = f"Bearer {settings.api_token}"
        if not authorization or not secrets.compare_digest(authorization, expected):
            raise HTTPException(401, "Missing or invalid API token")

    auth = [Depends(require_token)]

    def get_visit_or_404(vid: str) -> dict[str, Any]:
        visit = store.get(vid)
        if not visit:
            raise HTTPException(404, "Visit not found")
        return visit

    def check_template(tid: str) -> None:
        if tid not in TEMPLATES:
            raise HTTPException(422, f"Unknown template '{tid}'")

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "version": __version__,
            "transcriber": stt.name,
            "llm": llm.name,
            "auth_required": bool(settings.api_token),
        }

    @app.get("/api/templates", dependencies=auth)
    def list_templates() -> list[dict[str, str]]:
        return [t.public() for t in TEMPLATES.values()]

    @app.get("/api/visits", dependencies=auth)
    def list_visits() -> list[dict[str, Any]]:
        return store.list()

    @app.post("/api/visits", dependencies=auth, status_code=201)
    def create_visit(body: VisitCreate) -> dict[str, Any]:
        check_template(body.template)
        return store.create(**body.model_dump())

    @app.get("/api/visits/{vid}", dependencies=auth)
    def get_visit(vid: str) -> dict[str, Any]:
        return get_visit_or_404(vid)

    @app.patch("/api/visits/{vid}", dependencies=auth)
    def update_visit(vid: str, body: VisitUpdate) -> dict[str, Any]:
        get_visit_or_404(vid)
        if body.template is not None:
            check_template(body.template)
        return store.update(vid, **body.model_dump()) or {}

    @app.delete("/api/visits/{vid}", dependencies=auth, status_code=204)
    def delete_visit(vid: str) -> None:
        if not store.delete(vid):
            raise HTTPException(404, "Visit not found")

    @app.post("/api/visits/{vid}/transcribe", dependencies=auth)
    def transcribe(vid: str, audio: Annotated[UploadFile, File()]) -> dict[str, Any]:
        visit = get_visit_or_404(vid)
        data = audio.file.read(settings.max_upload_mb * 1024 * 1024 + 1)
        if len(data) > settings.max_upload_mb * 1024 * 1024:
            raise HTTPException(413, f"Audio exceeds {settings.max_upload_mb} MB")
        if not data:
            raise HTTPException(422, "Empty audio upload")
        try:
            text = stt.transcribe(data, audio.filename or "audio.webm")
        except TranscriptionError as e:
            raise HTTPException(503, str(e)) from e
        transcript = f"{visit['transcript']}\n{text}".strip() if visit["transcript"] else text
        return store.update(vid, transcript=transcript) or {}

    @app.post("/api/visits/{vid}/generate", dependencies=auth)
    def generate(vid: str, body: GenerateRequest) -> dict[str, Any]:
        visit = get_visit_or_404(vid)
        template_id = body.template or visit["template"]
        check_template(template_id)
        if not visit["transcript"].strip():
            raise HTTPException(422, "This visit has no transcript yet")
        prompt = build_user_prompt(TEMPLATES[template_id], visit["transcript"], body.instructions)
        try:
            note = llm.generate(prompt)
        except NoteGenerationError as e:
            raise HTTPException(502, str(e)) from e
        return store.update(vid, note=note, template=template_id) or {}

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app
