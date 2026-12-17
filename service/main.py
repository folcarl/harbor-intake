"""A single-process loopback fixture. Never send real applicant data."""
import asyncio
import os
import secrets
import time
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Depends, FastAPI, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictBool

from .flow import Flow, Reply, VERSION, TTL

API = "/api/v1/agent/sessions"
bearer = HTTPBearer(auto_error=False)


class NewSession(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_channel: Literal["poster", "store", "direct"]
    consent: StrictBool
    consent_version: str
    consent_at: AwareDatetime


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=200)


@dataclass
class Session:
    flow: Flow
    token: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    expires: float = field(default_factory=lambda: time.monotonic() + TTL)
    last_key: UUID | None = None


class Problem(Exception):
    def __init__(self, code, message, status=400):
        self.code, self.message, self.status = code, message, status
        super().__init__(message)


sessions: dict[UUID, Session] = {}


def expire():
    for key, item in list(sessions.items()):
        if item.expires <= time.monotonic():
            del sessions[key]


async def sweep():
    while True:
        await asyncio.sleep(5)
        expire()


@asynccontextmanager
async def lifespan(_):
    if os.getenv("HARBOR_DEMO") != "1":
        raise RuntimeError("Use the local demo setup")
    task = asyncio.create_task(sweep())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        sessions.clear()


app = FastAPI(title="Harbor Intake", version="1.0", lifespan=lifespan)


@app.middleware("http")
async def no_cache(request, call_next):
    result = await call_next(request)
    if request.url.path.startswith("/api/"):
        result.headers["Cache-Control"] = "no-store"
    return result


@app.exception_handler(Problem)
async def problem(request, exc):
    return JSONResponse({"code": exc.code, "message": exc.message}, status_code=exc.status)


@app.exception_handler(RequestValidationError)
async def bad_input(request, exc):
    return JSONResponse({"code": "INPUT", "message": "请检查演示字段"}, status_code=422)


async def current(session_id: UUID,
                  auth: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    expire()
    item = sessions.get(session_id)
    if item is None or auth is None or not secrets.compare_digest(item.token, auth.credentials):
        raise Problem("GONE", "会话已结束", 401)
    return item


Active = Annotated[Session, Depends(current)]


def mock_model(payload):
    """Stub that only receives a field name and an ordinal."""
    return payload["choice_id"]


@app.post(API, status_code=201)
async def begin(form: NewSession):
    if not form.consent or form.consent_version != VERSION:
        raise Problem("CONSENT", "请先确认当前版本", 403)
    if abs((datetime.now(timezone.utc)-form.consent_at).total_seconds()) > 300:
        raise Problem("CLOCK", "请确认时间")
    expire()
    if len(sessions) >= 256:
        raise Problem("LIMIT", "演示繁忙", 429)
    item = Session(Flow(form.source_channel, form.consent_at))
    sessions[item.flow.id] = item
    return {"session_id": item.flow.id, "token": item.token, "expires_in": TTL,
            "view": item.flow.latest}


@app.get(API + "/{session_id}", response_model=Reply)
async def resume(item: Active):
    return item.flow.latest


@app.post(API + "/{session_id}/messages", response_model=Reply)
async def message(form: Message, item: Active,
                  idempotency_key: Annotated[UUID | None, Header()] = None):
    if idempotency_key is None or item.last_key != idempotency_key:
        item.flow.latest = item.flow.step(form.text, mock_model)
        item.last_key = idempotency_key
    return item.flow.latest


@app.get(API + "/{session_id}/copy")
async def download(item: Active):
    return item.flow.snapshot()


@app.delete(API + "/{session_id}", status_code=204)
async def withdraw(item: Active):
    sessions.pop(item.flow.id, None)
    return Response(status_code=204)


@app.get("/api/v1/health")
async def health():
    return {"status": "ready"}


static = Path(__file__).resolve().parents[1] / "static"
if static.is_dir():
    app.mount("/", StaticFiles(directory=static, html=True), name="mobile")
