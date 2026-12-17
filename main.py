"""JARVIS: local voice + text assistant. Run: python main.py, then open http://localhost:8000"""
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel

from jarvis.llm import BrainOffline, OllamaError, stream_chat
from jarvis.stt import transcribe
from jarvis.tts import synthesize

WEB = Path(__file__).resolve().parent / "web"
MAX_AUDIO_BYTES = 10 * 1024 * 1024  # ~10 min of mic audio
OFFLINE_MSG = "Brain offline: start it with `sudo systemctl start ollama` (or `ollama serve`)."

app = FastAPI(title="JARVIS")
# Only answer requests addressed to this machine (blocks DNS-rebinding from web pages)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
app.mount("/static", StaticFiles(directory=WEB), name="static")


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    messages: list[Message]


class TTSRequest(BaseModel):
    text: str


@app.get("/")
def index():
    return FileResponse(WEB / "index.html")


@app.post("/api/chat")
async def chat(req: ChatRequest):
    if not req.messages or not req.messages[-1].content.strip():
        raise HTTPException(400, "Empty message")
    tokens = stream_chat([m.model_dump() for m in req.messages])
    try:
        first = await anext(tokens, "")  # surface BrainOffline before the response starts
    except BrainOffline:
        return PlainTextResponse(OFFLINE_MSG, status_code=503)
    except OllamaError as e:
        return PlainTextResponse(f"Brain error: {e}. If the model is missing, run `ollama pull qwen3:4b`.", status_code=502)

    async def body():
        yield first
        try:
            async for t in tokens:
                yield t
        except (BrainOffline, OllamaError) as e:
            yield f"\n[Reply cut off: {e}]"

    return StreamingResponse(body(), media_type="text/plain; charset=utf-8")


@app.post("/api/stt")
def stt(audio: UploadFile = File(...)):
    data = audio.file.read(MAX_AUDIO_BYTES + 1)
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "Recording too long")
    return {"text": transcribe(data)}


@app.post("/api/tts")
def tts(req: TTSRequest):
    if not req.text.strip():
        raise HTTPException(400, "Empty text")
    return Response(synthesize(req.text), media_type="audio/wav")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
