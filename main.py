"""JARVIS: a simple chatbot powered by Claude. Run: python main.py, then open http://localhost:8000"""
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel

from jarvis.llm import BrainError, BrainOffline, stream_chat

WEB = Path(__file__).resolve().parent / "web"
OFFLINE_MSG = "Can't start the Claude CLI. Check it works: run `claude` in a terminal."

app = FastAPI(title="JARVIS")
# Only answer requests addressed to this machine (blocks DNS-rebinding from web pages)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
app.mount("/static", StaticFiles(directory=WEB), name="static")


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    messages: list[Message]


@app.get("/")
def index():
    return FileResponse(WEB / "index.html")


@app.post("/api/chat")
async def chat(req: ChatRequest, request: Request):
    if not req.messages or not req.messages[-1].content.strip():
        raise HTTPException(400, "Empty message")
    tokens = stream_chat([m.model_dump() for m in req.messages])
    try:
        first = await anext(tokens, "")  # surface BrainOffline before the response starts
    except BrainOffline as e:
        return PlainTextResponse(f"{OFFLINE_MSG} ({e})", status_code=503)
    except BrainError as e:
        return PlainTextResponse(f"Claude error: {e}", status_code=502)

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
