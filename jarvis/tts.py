"""Text to speech with Kokoro (offline), British male voice "George".

Fast path: the `jarvis-voice` service on the GPU (jarvis/voice_gpu.py, private Unix socket), ~0.35 s for 6 words.
Fallback: the int8 ONNX model on the CPU (~1.4x real time, much slower) if that service is down.
The page asks for one piece at a time and plays it while the next is made.
"""
import io
import os
import threading
import wave
from functools import lru_cache
from pathlib import Path

import httpx
import numpy as np

MODELS = Path(__file__).resolve().parent.parent / "models" / "kokoro"
GPU_SOCKET = os.environ.get("JARVIS_VOICE_SOCKET") or os.path.join(
    os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"), "jarvis-voice", "voice.sock")
VOICE = os.environ.get("JARVIS_VOICE", "bm_george")
SPEED = float(os.environ.get("JARVIS_VOICE_SPEED", "1.05"))
_lock = threading.Lock()   # one sentence at a time: keeps order and doesn't fight over the CPU


@lru_cache(maxsize=1)
def _kokoro():
    from kokoro_onnx import Kokoro   # only loaded if the GPU voice is down
    return Kokoro(str(MODELS / "kokoro-v1.0.int8.onnx"), str(MODELS / "voices-v1.0.bin"))


def _gpu(text: str) -> bytes:
    with httpx.Client(transport=httpx.HTTPTransport(uds=GPU_SOCKET), timeout=30) as c:
        r = c.post("http://localhost/tts", json={"text": text})
        r.raise_for_status()
        return r.content


def synthesize(text: str) -> bytes:
    if not text.strip():
        raise ValueError("empty text")
    try:
        return _gpu(text)
    except httpx.HTTPError:
        pass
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
