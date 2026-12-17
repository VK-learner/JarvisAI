import io
import wave

from jarvis import stt, tts


def test_split_sentences():
    assert tts.split_sentences("Hi. How are you? Fine!") == ["Hi.", "How are you?", "Fine!"]


def test_split_sentences_ignores_blank():
    assert tts.split_sentences("   ") == []


def test_synthesize_returns_wav():
    audio = tts.synthesize("Hello")
    assert audio[:4] == b"RIFF"
    assert len(audio) > 1000


def test_roundtrip_speech_to_text():
    text = stt.transcribe(tts.synthesize("Hello world, this is a test."))
    assert "hello" in text.lower()


def silence_wav(seconds=1.0, rate=16000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(rate * seconds))
    return buf.getvalue()


def test_transcribe_silence_is_empty():
    assert stt.transcribe(silence_wav()) == ""
