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
