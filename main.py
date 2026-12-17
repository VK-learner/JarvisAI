"""JARVIS: local voice + text assistant. Run: python main.py, then open http://localhost:8000"""
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from jarvis.llm import BrainOffline, stream_chat
from jarvis.stt import transcribe
from jarvis.tts import synthesize

WEB = Path(__file__).resolve().parent / "web"
OFFLINE_MSG = "Brain offline: start it with `sudo systemctl start ollama` (or `ollama serve`)."

app = FastAPI(title="JARVIS")
app.mount("/static", StaticFiles(directory=WEB), name="static")


class ChatRequest(BaseModel):
    messages: list[dict]


class TTSRequest(BaseModel):
    text: str


@app.get("/")
def index():
    return FileResponse(WEB / "index.html")


@app.post("/api/chat")
async def chat(req: ChatRequest):
    if not req.messages or not str(req.messages[-1].get("content", "")).strip():
        raise HTTPException(400, "Empty message")
    tokens = stream_chat(req.messages)
    try:
        first = await anext(tokens, "")  # surface BrainOffline before the response starts
    except BrainOffline:
        return PlainTextResponse(OFFLINE_MSG, status_code=503)

    async def body():
        yield first
        try:
            async for t in tokens:
                yield t
        except BrainOffline:
            yield "\n[" + OFFLINE_MSG + "]"

    return StreamingResponse(body(), media_type="text/plain; charset=utf-8")


@app.post("/api/stt")
def stt(audio: UploadFile = File(...)):
    return {"text": transcribe(audio.file.read())}


@app.post("/api/tts")
def tts(req: TTSRequest):
    if not req.text.strip():
        raise HTTPException(400, "Empty text")
    return Response(synthesize(req.text), media_type="audio/wav")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
