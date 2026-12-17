import io
import wave

import pytest

from jarvis import stt, tts


def test_synthesize_returns_wav_with_speech():
    data = tts.synthesize("Hey VK.")
    with wave.open(io.BytesIO(data)) as w:
        assert w.getnchannels() == 1
        assert w.getsampwidth() == 2
        assert w.getnframes() > w.getframerate() * 0.3  # at least ~0.3 s of audio


def test_synthesize_uses_george_by_default():
    assert tts.VOICE == "bm_george"


def test_synthesize_rejects_empty_text():
    with pytest.raises(ValueError):
        tts.synthesize("   ")


def test_roundtrip_speech_to_text():
    text = stt.transcribe(tts.synthesize("Open the network settings."))
    assert "network" in text.lower()


def test_transcribe_silence_is_empty():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes(b"\0\0" * 16000)
    assert stt.transcribe(buf.getvalue()) == ""


def test_falls_back_to_cpu_when_gpu_service_is_down(monkeypatch):
    monkeypatch.setattr(stt, "GPU_SOCKET", "/nonexistent/whisper.sock")   # service down
    assert "network" in stt.transcribe(tts.synthesize("Open the network settings.")).lower()


def test_tts_falls_back_to_cpu_when_gpu_voice_is_down(monkeypatch):
    monkeypatch.setattr(tts, "GPU_SOCKET", "/nonexistent/voice.sock")   # service down
    data = tts.synthesize("Hey VK.")
    with wave.open(io.BytesIO(data)) as w:
        assert w.getnframes() > w.getframerate() * 0.3


def test_tts_uses_gpu_voice_when_up(monkeypatch):
    monkeypatch.setattr(tts, "_gpu", lambda text: b"RIFF-from-gpu")
    assert tts.synthesize("Hey VK.") == b"RIFF-from-gpu"


def test_gpu_services_use_private_sockets_not_tcp_ports():
    import os
    for path in (stt.GPU_SOCKET, tts.GPU_SOCKET):
        assert path.endswith(".sock")
        assert path.startswith(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
