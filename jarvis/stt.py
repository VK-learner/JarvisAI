"""Speech to text with faster-whisper (local, CPU int8)."""
import io
from functools import lru_cache

from faster_whisper import WhisperModel

MODEL_SIZE = "base"


@lru_cache(maxsize=1)
def _model() -> WhisperModel:
    return WhisperModel(MODEL_SIZE, device="cpu", compute_type="int8")


def transcribe(audio: bytes) -> str:
    segments, _ = _model().transcribe(io.BytesIO(audio), language="en", vad_filter=True, beam_size=1)
    return " ".join(s.text.strip() for s in segments).strip()
