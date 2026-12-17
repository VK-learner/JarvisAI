import pytest
from fastapi.testclient import TestClient

import main
from jarvis.llm import BrainOffline


@pytest.fixture
def client(monkeypatch):
    async def fake_stream(messages, model=None):
        for t in ["Good ", "evening."]:
            yield t

    monkeypatch.setattr(main, "stream_chat", fake_stream)
    monkeypatch.setattr(main, "synthesize", lambda text: b"RIFF....WAVE")
    monkeypatch.setattr(main, "transcribe", lambda audio: "hello jarvis")
    return TestClient(main.app)


def test_index_served(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "JARVIS" in r.text


def test_chat_streams_tokens(client):
    r = client.post("/api/chat", json={"messages": [{"role": "user", "content": "hi"}]})
    assert r.status_code == 200
    assert r.text == "Good evening."


def test_chat_rejects_empty_message(client):
    r = client.post("/api/chat", json={"messages": [{"role": "user", "content": "   "}]})
    assert r.status_code == 400


def test_chat_brain_offline_returns_503(client, monkeypatch):
    async def offline(messages, model=None):
        raise BrainOffline("refused")
        yield  # pragma: no cover

    monkeypatch.setattr(main, "stream_chat", offline)
    r = client.post("/api/chat", json={"messages": [{"role": "user", "content": "hi"}]})
    assert r.status_code == 503
    assert "Brain offline" in r.text


def test_tts_returns_wav(client):
    r = client.post("/api/tts", json={"text": "Hello"})
    assert r.status_code == 200
    assert r.headers["content-type"] == "audio/wav"


def test_stt_returns_text(client):
    r = client.post("/api/stt", files={"audio": ("a.webm", b"xxxx", "audio/webm")})
    assert r.json() == {"text": "hello jarvis"}
