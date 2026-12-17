"""Text to speech with Piper (local)."""
import io
import re
import wave
from functools import lru_cache
from pathlib import Path

from piper_tts import PiperVoice

VOICE_PATH = Path(__file__).resolve().parent.parent / "models" / "piper" / "en_GB-alan-medium.onnx"


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


@lru_cache(maxsize=1)
def _voice() -> PiperVoice:
    return PiperVoice.load(VOICE_PATH)


def synthesize(text: str) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        _voice().synthesize_wav(text, w)
    return buf.getvalue()
