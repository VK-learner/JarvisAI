"""JARVIS: a technical chatbot powered by Claude or Gemini, with offline voice (Kokoro + Whisper). Run: python main.py, then open http://localhost:8000"""
import asyncio
from pathlib import Path

import av
from typing import Literal

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, field_validator

from jarvis.stt import transcribe
from jarvis.tailnet import detect as detect_tailnet
from jarvis.tts import synthesize
from jarvis.llm import (DEFAULT_MODEL, MODELS, NAME, BrainError, BrainOffline, get_model, is_available,
                        pick_model, stream_chat)

WEB = Path(__file__).resolve().parent / "web"
MAX_AUDIO_BYTES = 10 * 1024 * 1024  # ~10 min of mic audio
MAX_TTS_CHARS = 1000                # the page sends one sentence at a time

app = FastAPI(title="JARVIS")
app.mount("/static", StaticFiles(directory=WEB), name="static")
LOCAL_HOSTS = {"localhost", "127.0.0.1"}
LOCAL_ORIGINS = {"http://localhost:8000", "http://127.0.0.1:8000"}
PORT = 8000            # this Jetson only (browser, floating widget)
TAILNET_PORT = 8001    # only Tailscale Serve forwards here: https://<this Jetson>.<tailnet>.ts.net
TAILNET_HOST, TAILNET_USERS = detect_tailnet()


@app.middleware("http")
async def guard(request, call_next):
    host = (request.headers.get("host") or "").rsplit(":", 1)[0].lower()
    login = request.headers.get("tailscale-user-login")
    if (request.scope.get("server") or (None, None))[1] == TAILNET_PORT:
        # Came through Tailscale Serve: always the Jetson owner's Tailscale account (header added by Serve),
        # whatever Host the visitor claims
        if not TAILNET_HOST or login not in TAILNET_USERS:
            return PlainTextResponse("Forbidden: this JARVIS belongs to someone else", status_code=403)
    else:
        # This Jetson only. Only answer requests addressed to this machine (blocks DNS rebinding)
        if host not in LOCAL_HOSTS:
            return PlainTextResponse("Invalid host header", status_code=400)
        if login is not None:   # forwarded by Tailscale to the wrong port
            return PlainTextResponse("Forbidden", status_code=403)
    # Browsers send Origin on cross-site POSTs: refuse any that don't come from JARVIS's own page
    allowed = LOCAL_ORIGINS | ({f"https://{TAILNET_HOST}"} if TAILNET_HOST else set())
    origin = request.headers.get("origin")
    if request.method == "POST" and origin and origin not in allowed:
        return PlainTextResponse("Forbidden", status_code=403)
    response = await call_next(request)
    if request.method == "GET":
        response.headers["Cache-Control"] = "no-cache"  # always check for a newer page/script/style
    return response


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class TTSRequest(BaseModel):
    text: str


class ChatRequest(BaseModel):
    messages: list[Message]
    model: str | None = None
    spoken: bool = False     # asked by voice: Auto prefers the fastest model

    @field_validator("model")
    @classmethod
    def known_model(cls, v):
        if v is not None and v not in MODELS:
            raise ValueError("unknown model")
        return v


@app.get("/")
def index():
    return FileResponse(WEB / "index.html")


@app.get("/api/models")
def models():
    return {
        "default": DEFAULT_MODEL,
        "models": [{"id": m.id, "label": m.label, "available": is_available(m)} for m in MODELS.values()],
    }


@app.post("/api/chat")
async def chat(req: ChatRequest, request: Request):
    if not req.messages or not req.messages[-1].content.strip():
        raise HTTPException(400, "Empty message")
    messages = [m.model_dump() for m in req.messages]
    model_id = req.model or DEFAULT_MODEL
    if model_id == "auto":
        model_id = pick_model(messages, spoken=req.spoken)
    model = get_model(model_id)
    who = NAME[model.provider]
    tokens = stream_chat(messages, model_id)
    try:
        first = await anext(tokens, "")  # surface BrainOffline before the response starts
    except BrainOffline as e:
        cli = who.lower()
        return PlainTextResponse(f"Can't start the {who} CLI. Check it works: run `{cli}` in a terminal. ({e})", status_code=503)
    except BrainError as e:
        return PlainTextResponse(f"{who} error: {e}", status_code=502)

    async def body():
        yield first
        try:
            async for t in tokens:
                if await request.is_disconnected():  # Stop button / closed page
                    break
                yield t
        except (BrainOffline, BrainError) as e:
            yield f"\n[Reply cut off: {e}]"
        finally:
            await tokens.aclose()  # ends the Claude CLI right away

    return StreamingResponse(body(), media_type="text/plain; charset=utf-8",
                             headers={"X-Jarvis-Model": model.label})   # which model answered (for Auto)


@app.post("/api/stt")
def stt(audio: UploadFile = File(...)):
    data = audio.file.read(MAX_AUDIO_BYTES + 1)
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "Recording too long")
    try:
        return {"text": transcribe(data)}
    except av.error.FFmpegError:
        raise HTTPException(400, "Couldn't read the recording. Please try again.")


@app.post("/api/tts")
def tts(req: TTSRequest):
    if not req.text.strip():
        raise HTTPException(400, "Empty text")
    if len(req.text) > MAX_TTS_CHARS:
        raise HTTPException(413, "Text too long")
    return Response(synthesize(req.text), media_type="audio/wav")


if __name__ == "__main__":
    import threading

    import uvicorn

    # Load and warm up the voice now, so the first spoken reply isn't slow
    # (speech recognition runs in the separate jarvis-whisper service)
    threading.Thread(target=lambda: synthesize("Ready."), daemon=True).start()

    async def serve_both():
        # Two doors into the same app: 8000 for this Jetson, 8001 for Tailscale Serve (owner check always on)
        servers = [uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=p)) for p in (PORT, TAILNET_PORT)]
        await asyncio.gather(*(srv.serve() for srv in servers))

    asyncio.run(serve_both())
