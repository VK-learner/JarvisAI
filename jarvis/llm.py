"""Talks to the local Ollama server and streams JARVIS's reply."""
import json
import os
from typing import AsyncIterator

import httpx

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
DEFAULT_MODEL = os.environ.get("JARVIS_MODEL", "qwen3:4b")
SYSTEM_PROMPT = (
    "You are JARVIS, a calm, witty British AI assistant. "
    "Keep answers short and spoken-friendly. Avoid markdown, lists and emojis unless asked."
)


TIMEOUT = httpx.Timeout(connect=5, read=180, write=30, pool=5)  # first token can be slow while the model loads


class BrainOffline(Exception):
    """Ollama is not reachable (or stopped answering)."""


class OllamaError(Exception):
    """Ollama is running but returned an error (e.g. model not pulled, out of memory)."""


async def stream_chat(
    messages: list[dict], model: str | None = None, transport: httpx.AsyncBaseTransport | None = None
) -> AsyncIterator[str]:
    payload = {
        "model": model or DEFAULT_MODEL,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT}, *messages],
        "stream": True,
        "think": False,
        "keep_alive": "5m",
        "options": {"num_ctx": int(os.environ.get("JARVIS_CTX", "2048"))},  # smaller KV cache so the model fits on the 8 GB GPU
    }
    try:
        async with httpx.AsyncClient(base_url=OLLAMA_URL, transport=transport, timeout=TIMEOUT) as client:
            async with client.stream("POST", "/api/chat", json=payload) as resp:
                if resp.status_code != 200:
                    raw = (await resp.aread()).decode(errors="replace")
                    try:
                        reason = json.loads(raw).get("error", raw)
                    except ValueError:
                        reason = raw
                    raise OllamaError(reason[:300] or f"HTTP {resp.status_code}")
                async for line in resp.aiter_lines():
                    if not line.strip():
                        continue
                    chunk = json.loads(line)
                    if chunk.get("error"):
                        raise OllamaError(str(chunk["error"])[:300])
                    token = chunk.get("message", {}).get("content", "")
                    if token:
                        yield token
                    if chunk.get("done"):
                        return
    except httpx.TransportError as e:
        raise BrainOffline(str(e)) from e
