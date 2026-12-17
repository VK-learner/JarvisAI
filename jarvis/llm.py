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


class BrainOffline(Exception):
    """Ollama is not reachable."""


async def stream_chat(
    messages: list[dict], model: str | None = None, transport: httpx.AsyncBaseTransport | None = None
) -> AsyncIterator[str]:
    payload = {
        "model": model or DEFAULT_MODEL,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT}, *messages],
        "stream": True,
        "think": False,
        "keep_alive": "5m",
    }
    try:
        async with httpx.AsyncClient(base_url=OLLAMA_URL, transport=transport, timeout=None) as client:
            async with client.stream("POST", "/api/chat", json=payload) as resp:
                if resp.status_code != 200:
                    raise BrainOffline(f"Ollama error {resp.status_code}: {(await resp.aread()).decode()[:200]}")
                async for line in resp.aiter_lines():
                    if not line.strip():
                        continue
                    chunk = json.loads(line)
                    token = chunk.get("message", {}).get("content", "")
                    if token:
                        yield token
                    if chunk.get("done"):
                        return
    except httpx.TransportError as e:
        raise BrainOffline(str(e)) from e
