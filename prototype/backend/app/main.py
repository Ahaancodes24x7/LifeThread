"""LifeThread API.

Phase 1 core (stateless, stores nothing):
  GET  /api/health · GET /api/sample · POST /api/extract · POST /api/mirror
Accounts & privacy (see auth.py, privacy.py, ledger.py):
  /api/auth/*  passwordless sign-in, sign-up, passkeys, sessions
  /api/me/*    view, export, correct, delete your data; /api/me/ledger is the consent ledger
Phase 2: /api/capabilities · /api/voice/transcribe · /api/stories
Phase 3: /api/circle/* (Care Circle, own database) · /api/bridge/match · /api/metrics/*
"""
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import ai, auth, bridge, circle, ledger, metrics, privacy, stt
from .auth import client_ip, current_session
from .extract import verify_ai_cards
from .ratelimit import hit
from .stories import StoriesOut, StoriesRequest, compose
from .config import settings
from .db import conn, purge_expired
from .engine import ENGINE_VERSION, compute
from .extract import ProposedCard, extract
from .models import Graph, MirrorRequest, MirrorResult
from .sample import RITIKA, RITIKA_STORY

app = FastAPI(title="LifeThread API", version="0.3.0", docs_url="/api/docs" if settings.dev else None,
              redoc_url=None, openapi_url="/api/openapi.json" if settings.dev else None)

ALLOWED_ORIGINS = set(settings.origins) | ({"http://localhost:5173", "http://127.0.0.1:5173"} if settings.dev else set())

app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(ALLOWED_ORIGINS),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["content-type", "x-lifethread"],
)


@app.middleware("http")
async def guard(request: Request, call_next):
    # CSRF: state-changing calls must carry our custom header (forces a CORS preflight cross-site)
    # and, when the browser sends an Origin, it must be ours. The session cookie is also SameSite=Strict.
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.url.path.startswith("/api/"):
        origin = request.headers.get("origin")
        if request.headers.get("x-lifethread") != "1" or (origin and origin not in ALLOWED_ORIGINS):
            return JSONResponse({"detail": "Request blocked."}, status_code=403)
    resp = await call_next(request)
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    resp.headers["Permissions-Policy"] = "camera=(), microphone=(self), geolocation=(), interest-cohort=()"
    if settings.cookie_secure:
        resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return resp


@app.on_event("startup")
def startup() -> None:
    conn()
    circle.conn()
    purge_expired()
    if settings.dev:
        print("[LifeThread] DEV MODE: one-time codes are printed here and shown next to the code box in the app. "
              "Do not use dev mode with real users.", flush=True)


app.include_router(auth.router)
app.include_router(privacy.router)
app.include_router(ledger.router)
app.include_router(circle.router)
app.include_router(bridge.router)
app.include_router(metrics.router)


class StoryIn(BaseModel):
    story: str = Field(min_length=1, max_length=4000)
    use_ai: bool = False  # opt-in per use; the story is then sent to Anthropic for this one request


class ExtractOut(BaseModel):
    extractor: str
    cards: list[ProposedCard]
    fallback_reason: Optional[str] = None


class SampleOut(BaseModel):
    graph: Graph
    story: str


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "engine_version": ENGINE_VERSION, "phase": 3}


@app.get("/api/capabilities")
def capabilities() -> dict:
    """What this server can do, so the UI only offers what works (and says where data would go)."""
    return {"llm": ai.available(), "llm_model": ai.MODEL if ai.available() else None,
            "stt": stt.engine() is not None, "stt_engine": stt.engine(),
            "stt_max_seconds": stt.MAX_SECONDS}


@app.get("/api/sample", response_model=SampleOut)
def sample() -> SampleOut:
    return SampleOut(graph=RITIKA, story=RITIKA_STORY)


@app.post("/api/extract", response_model=ExtractOut)
def extract_story(body: StoryIn, request: Request) -> ExtractOut:
    if body.use_ai:
        if not ai.available():
            return ExtractOut(extractor="rules-v1", cards=extract(body.story),
                              fallback_reason="AI reading isn't set up on this server, so the built-in reader was used.")
        hit(f"ai:{client_ip(request)}", 10, 3600)
        ledger.record_if_signed_in(current_session(request), "ai_reading", ["The story text you typed or said"],
                                   "Anthropic (AI processor), for this one request")
        try:
            cards = verify_ai_cards(ai.read_story(body.story), body.story)
            return ExtractOut(extractor=f"claude ({ai.MODEL}) + checks", cards=cards)
        except ai.AIUnavailable as e:
            return ExtractOut(extractor="rules-v1", cards=extract(body.story),
                              fallback_reason=f"{e} The built-in reader was used instead.")
    return ExtractOut(extractor="rules-v1", cards=extract(body.story))


@app.post("/api/voice/transcribe")
async def voice_transcribe(request: Request, lang: str = "hinglish") -> dict:
    """Raw audio body (audio/webm, audio/ogg, audio/mp4, audio/wav). Transcribed in memory, never stored."""
    ctype = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
    if ctype not in ("audio/webm", "audio/ogg", "audio/mp4", "audio/wav", "audio/x-wav", "audio/mpeg"):
        raise HTTPException(415, "Send the recording as audio.")
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > stt.MAX_BYTES:
        raise HTTPException(413, "That recording is too long. Keep it under a minute.")
    hit(f"stt:{client_ip(request)}", 20, 3600)
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > stt.MAX_BYTES:
            raise HTTPException(413, "That recording is too long. Keep it under a minute.")
    if lang not in ("hinglish", "en", "hi"):
        lang = "hinglish"
    try:
        from starlette.concurrency import run_in_threadpool
        return await run_in_threadpool(stt.transcribe, bytes(body), lang)
    except stt.STTError as e:
        raise HTTPException(e.status, e.message)
    finally:
        body.clear()


@app.post("/api/stories", response_model=StoriesOut)
def stories(body: StoriesRequest, request: Request) -> StoriesOut:
    """Stateless: composes Promise Stories from the graph sent. Nothing is stored."""
    if body.narrate_ai and ai.available():
        hit(f"ai:{client_ip(request)}", 10, 3600)
        ledger.record_if_signed_in(current_session(request), "ai_wording",
                                   ["Story wording and names, with amounts replaced by placeholders"],
                                   "Anthropic (AI processor), for this one request")
    return compose(body)


@app.post("/api/mirror", response_model=MirrorResult)
def mirror(body: MirrorRequest) -> MirrorResult:
    return compute(body)
