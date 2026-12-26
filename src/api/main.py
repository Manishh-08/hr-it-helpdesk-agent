"""FastAPI backend serving text chat, voice pipeline, health check, and static UI."""

from __future__ import annotations

import base64
import logging
from contextlib import asynccontextmanager
from pathlib import Path

import psycopg
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from qdrant_client import QdrantClient

from src.agent.orchestrator import (
    run_helpdesk_agent,
    shutdown_mcp_server,
    startup_mcp_server,
)
from src.config import get_settings
from src.models import AgentResponse, ChatRequest, VoiceResponse
from src.rag.ingest import ensure_ingested
from src.voice.audio_pipeline import synthesize_speech, transcribe_audio

settings = get_settings()
logging.basicConfig(
    level=settings.log_level,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parent / "static"
INDEX_HTML = STATIC_DIR / "index.html"


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        count = ensure_ingested()
        logger.info("Startup RAG check complete (%d policy points ready).", count)
    except Exception as exc:
        logger.warning("Startup policy auto-ingestion deferred/failed: %s", exc)
    try:
        await startup_mcp_server()
    except Exception as exc:
        logger.warning("Persistent MCP startup deferred/failed (will use per-call fallback): %s", exc)
    try:
        yield
    finally:
        await shutdown_mcp_server()


app = FastAPI(
    title="IT-HR Helpdesk Agent",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health() -> JSONResponse:
    """Verify live connectivity to PostgreSQL and Qdrant."""
    checks: dict[str, str] = {}
    ok = True

    try:
        with psycopg.connect(settings.database_url, connect_timeout=3) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()
        checks["postgres"] = "ok"
    except Exception as exc:
        ok = False
        checks["postgres"] = f"error: {type(exc).__name__}"

    try:
        qdrant = QdrantClient(url=settings.qdrant_url, timeout=3, check_compatibility=False)
        qdrant.get_collections()
        checks["qdrant"] = "ok"
    except Exception as exc:
        ok = False
        checks["qdrant"] = f"error: {type(exc).__name__}"

    payload = {"status": "ok" if ok else "degraded", **checks}
    return JSONResponse(status_code=200 if ok else 503, content=payload)


@app.get("/")
async def index() -> FileResponse:
    if not INDEX_HTML.exists():
        raise HTTPException(status_code=404, detail="UI index.html not found.")
    return FileResponse(INDEX_HTML)


@app.post("/api/chat", response_model=AgentResponse)
async def chat(request: ChatRequest) -> AgentResponse:
    """Text chat endpoint routed through the single guarded orchestrator."""
    return await run_helpdesk_agent(request.query, channel="text")


@app.post("/api/voice", response_model=VoiceResponse)
async def voice(audio: UploadFile = File(...)) -> VoiceResponse:
    """Push-to-talk voice endpoint: STT -> run_helpdesk_agent() -> TTS."""
    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Audio upload is empty.")

    try:
        transcript = await transcribe_audio(audio_bytes, filename=audio.filename or "recording.webm")
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Transcription failed: {exc}") from exc

    if not transcript:
        raise HTTPException(status_code=422, detail="Could not transcribe any speech from the audio.")

    # Single guarded pipeline invariant: voice uses exact same orchestrator & guardrails as text.
    agent_response = await run_helpdesk_agent(transcript, channel="voice")

    # Output PII redaction has ALREADY run inside run_helpdesk_agent() before TTS synthesis.
    try:
        mp3_bytes = await synthesize_speech(agent_response.answer)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Speech synthesis failed: {exc}") from exc

    audio_b64 = ""
    if mp3_bytes:
        encoded = base64.b64encode(mp3_bytes).decode("ascii")
        audio_b64 = f"data:audio/mpeg;base64,{encoded}"

    return VoiceResponse(
        transcript=transcript,
        agent_response=agent_response,
        audio_base64=audio_b64,
    )
