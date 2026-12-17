import json
import httpx
import pytest

from jarvis import llm


def ndjson(*chunks):
    return "\n".join(json.dumps(c) for c in chunks) + "\n"


async def collect(it):
    return [t async for t in it]


async def test_stream_chat_yields_tokens_in_order():
    body = ndjson(
        {"message": {"content": "Hello"}, "done": False},
        {"message": {"content": ", sir"}, "done": False},
        {"message": {"content": ""}, "done": True},
    )
    transport = httpx.MockTransport(lambda req: httpx.Response(200, text=body))
    tokens = await collect(llm.stream_chat([{"role": "user", "content": "hi"}], transport=transport))
    assert tokens == ["Hello", ", sir"]


async def test_stream_chat_payload():
    seen = {}

    def handler(req):
        seen.update(json.loads(req.content))
        return httpx.Response(200, text=ndjson({"message": {"content": ""}, "done": True}))

    await collect(llm.stream_chat([{"role": "user", "content": "hi"}], transport=httpx.MockTransport(handler)))
    assert seen["think"] is False
    assert seen["stream"] is True
    assert seen["keep_alive"] == "5m"
    assert seen["model"] == "qwen3:4b"
    assert seen["messages"][0]["role"] == "system"
    assert "JARVIS" in seen["messages"][0]["content"]
    assert seen["messages"][1] == {"role": "user", "content": "hi"}


async def test_stream_chat_offline_raises_brain_offline():
    def handler(req):
        raise httpx.ConnectError("refused")

    with pytest.raises(llm.BrainOffline):
        await collect(llm.stream_chat([{"role": "user", "content": "hi"}], transport=httpx.MockTransport(handler)))


async def test_model_missing_raises_ollama_error_with_reason():
    transport = httpx.MockTransport(lambda req: httpx.Response(404, json={"error": "model 'qwen3:4b' not found"}))
    with pytest.raises(llm.OllamaError, match="not found"):
        await collect(llm.stream_chat([{"role": "user", "content": "hi"}], transport=transport))


async def test_error_line_mid_stream_raises():
    body = ndjson({"message": {"content": "Hel"}, "done": False}, {"error": "out of memory"})
    transport = httpx.MockTransport(lambda req: httpx.Response(200, text=body))
    with pytest.raises(llm.OllamaError, match="out of memory"):
        await collect(llm.stream_chat([{"role": "user", "content": "hi"}], transport=transport))


async def test_read_timeout_raises_brain_offline():
    def handler(req):
        raise httpx.ReadTimeout("slow")

    with pytest.raises(llm.BrainOffline):
        await collect(llm.stream_chat([{"role": "user", "content": "hi"}], transport=httpx.MockTransport(handler)))


def test_client_timeout_is_finite():
    assert llm.TIMEOUT.read is not None and llm.TIMEOUT.read <= 300


async def test_payload_uses_small_context_to_fit_gpu():
    seen = {}

    def handler(req):
        seen.update(json.loads(req.content))
        return httpx.Response(200, text=ndjson({"message": {"content": ""}, "done": True}))

    await collect(llm.stream_chat([{"role": "user", "content": "hi"}], transport=httpx.MockTransport(handler)))
    assert seen["options"]["num_ctx"] == 2048
