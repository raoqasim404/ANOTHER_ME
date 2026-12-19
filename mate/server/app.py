"""FastAPI gateway + single-page local chat UI."""
from __future__ import annotations

import json
import logging
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from mate.agent import Agent
from mate.brain import Brain
from mate.config import settings
from mate.memory.store import store
from mate.voice import VoiceTranscriptionError, VoiceUnavailable, transcriber

log = logging.getLogger(__name__)
brain = Brain()
agent = Agent(brain=brain)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    store.seed_owner_profile()
    await agent.prepare_integrations()
    yield
    await agent.close()


app = FastAPI(title="MATE · Another Me", version="0.1.0", docs_url="/api/docs", lifespan=lifespan)
WEB_ROOT = Path(__file__).resolve().parents[2] / "web"


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=12000)
    session_id: str = Field(default="default", min_length=1, max_length=100)
    fast_mode: bool = False


class ApprovalRequest(BaseModel):
    approval_id: str


@app.get("/api/health")
async def health() -> dict[str, Any]:
    agent.expire_pending()
    result = await brain.health()
    payload = {
        "ok": result["ok"],
        "mate": settings.mate_name,
        "brain": result,
        "tools": agent.tools.names(),
        "integrations": agent._mcp_manager.errors if agent._mcp_manager else [],
        "approval_queue": len(agent.pending),
    }
    if result.get("backend") == "ollama":
        # Keep the original health response field for existing Ollama consumers.
        payload["ollama"] = result
    return payload


@app.get("/api/history/{session_id}")
async def history(session_id: str) -> dict[str, Any]:
    return {"messages": store.history(session_id, limit=60)}


@app.post("/api/chat")
async def chat(body: ChatRequest) -> dict[str, Any]:
    try:
        return await agent.run(body.message, body.session_id, fast_mode=body.fast_mode)
    except Exception as e:
        log.exception("Chat failed")
        raise HTTPException(status_code=503, detail=str(e)) from e


@app.post("/api/chat/stream")
async def chat_stream(body: ChatRequest) -> StreamingResponse:
    async def events():
        try:
            async for event in agent.run_stream(body.message, body.session_id):
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        except Exception as exc:
            log.exception("Streaming chat failed")
            error = {"type": "error", "message": str(exc)}
            yield f"data: {json.dumps(error, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/voice/transcribe")
async def transcribe_voice(request: Request) -> dict[str, Any]:
    """Transcribe short push-to-talk audio locally; raw audio is deleted afterwards."""
    if not settings.mate_voice_enabled:
        raise HTTPException(status_code=503, detail="Local voice input is disabled in MATE settings.")
    language = request.headers.get("x-mate-language", "en").strip().lower()
    if language != "en":
        raise HTTPException(status_code=400, detail="Voice input is English-only for now.")
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    suffixes = {
        "audio/webm": ".webm",
        "audio/ogg": ".ogg",
        "audio/wav": ".wav",
        "audio/x-wav": ".wav",
        "audio/mp4": ".mp4",
        "audio/mpeg": ".mp3",
    }
    if content_type not in suffixes:
        raise HTTPException(status_code=415, detail="Unsupported audio format for local transcription.")

    temp_dir = Path(settings.mate_data_dir).expanduser() / "voice-tmp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    audio_path = temp_dir / f"{uuid.uuid4().hex}{suffixes[content_type]}"
    total_bytes = 0
    max_audio_bytes = 20 * 1024 * 1024
    try:
        with audio_path.open("wb") as audio_file:
            async for chunk in request.stream():
                total_bytes += len(chunk)
                if total_bytes > max_audio_bytes:
                    raise HTTPException(status_code=413, detail="Voice clip is too large; keep it under 20 MB.")
                audio_file.write(chunk)
        if total_bytes == 0:
            raise HTTPException(status_code=400, detail="No audio was received.")
        try:
            result = await run_in_threadpool(transcriber.transcribe, audio_path, language)
        except VoiceUnavailable as exc:
            raise HTTPException(status_code=501, detail=str(exc)) from exc
        except VoiceTranscriptionError as exc:
            log.error("Local voice transcription failed: %s", exc)
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except Exception as exc:
            log.exception("Local voice transcription failed")
            raise HTTPException(status_code=422, detail="Could not transcribe this audio clip locally.") from exc
        if not result["text"]:
            raise HTTPException(status_code=422, detail="No speech was detected in that clip.")
        return result
    finally:
        audio_path.unlink(missing_ok=True)


@app.post("/api/approve")
async def approve(body: ApprovalRequest) -> dict[str, Any]:
    result = await agent.approve(body.approval_id)
    if not result["ok"]:
        raise HTTPException(status_code=404, detail=result["message"])
    return result


@app.post("/api/reject")
async def reject(body: ApprovalRequest) -> dict[str, Any]:
    return {"ok": agent.reject(body.approval_id)}


@app.get("/api/activity/{session_id}")
async def activity(session_id: str) -> dict[str, Any]:
    if not session_id or len(session_id) > 100 or not all(
        char.isalnum() or char in "_-" for char in session_id
    ):
        raise HTTPException(status_code=400, detail="Invalid session id.")
    return {"events": store.recent_activity(session_id, limit=100)}


@app.get("/api/memories")
async def memories() -> dict[str, Any]:
    return {"facts": store.recent_facts(100)}


if WEB_ROOT.exists():
    app.mount("/assets", StaticFiles(directory=WEB_ROOT / "src"), name="assets")

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(WEB_ROOT / "index.html")
else:
    @app.get("/", include_in_schema=False)
    async def index_missing() -> dict[str, str]:
        return {"name": "MATE", "message": "Web UI not installed."}

