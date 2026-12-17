"""JARVIS: a technical chatbot powered by Claude or Gemini. Run: python main.py, then open http://localhost:8000"""
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, field_validator

from jarvis.llm import DEFAULT_MODEL, MODELS, NAME, BrainError, BrainOffline, get_model, is_available, stream_chat

WEB = Path(__file__).resolve().parent / "web"

app = FastAPI(title="JARVIS")
# Only answer requests addressed to this machine (blocks DNS-rebinding from web pages)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
app.mount("/static", StaticFiles(directory=WEB), name="static")
ALLOWED_ORIGINS = {"http://localhost:8000", "http://127.0.0.1:8000"}


@app.middleware("http")
async def same_origin_only(request, call_next):
    # Browsers send Origin on cross-site POSTs: refuse any that don't come from JARVIS's own page
    origin = request.headers.get("origin")
    if request.method == "POST" and origin and origin not in ALLOWED_ORIGINS:
        return PlainTextResponse("Forbidden", status_code=403)
    response = await call_next(request)
    if request.method == "GET":
        response.headers["Cache-Control"] = "no-cache"  # always check for a newer page/script/style
    return response


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    messages: list[Message]
    model: str | None = None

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
    who = NAME[get_model(req.model).provider]
    tokens = stream_chat([m.model_dump() for m in req.messages], req.model)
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

    return StreamingResponse(body(), media_type="text/plain; charset=utf-8")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
