"""Text to speech with Kokoro (offline), British male voice "George".

Uses the int8 model: about 1.4x faster than real time on the Jetson's CPU (the full model is slower
than real time). The page asks for one sentence at a time and plays it while the next is made.
"""
import io
import os
import threading
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np
from kokoro_onnx import Kokoro

MODELS = Path(__file__).resolve().parent.parent / "models" / "kokoro"
VOICE = os.environ.get("JARVIS_VOICE", "bm_george")
SPEED = float(os.environ.get("JARVIS_VOICE_SPEED", "1.05"))
_lock = threading.Lock()   # one sentence at a time: keeps order and doesn't fight over the CPU


@lru_cache(maxsize=1)
def _kokoro() -> Kokoro:
    return Kokoro(str(MODELS / "kokoro-v1.0.int8.onnx"), str(MODELS / "voices-v1.0.bin"))


def synthesize(text: str) -> bytes:
    if not text.strip():
        raise ValueError("empty text")
    with _lock:
        samples, rate = _kokoro().create(text, voice=VOICE, speed=SPEED, lang="en-gb")
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()
