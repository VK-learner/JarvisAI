"""Speech to text, offline.

Fast path: whisper.cpp on the Jetson's GPU (`jarvis-whisper` user service, private Unix socket), small.en.
Fallback: faster-whisper small.en on the CPU (~5 s instead of ~1 s) if that service isn't running.

small.en plus a list of technical words: on a real recording from the headset mic, base.en heard
"How do I check my IP address in Ubuntu?" as "I hope you like, check my ideas in the"; this setup got it right.
"""
import io
import os
import wave
from functools import lru_cache

import httpx
import numpy as np
from faster_whisper.audio import decode_audio

GPU_SOCKET = os.environ.get("JARVIS_WHISPER_SOCKET") or os.path.join(
    os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"), "jarvis-whisper", "whisper.sock")
MODEL_SIZE = os.environ.get("JARVIS_WHISPER", "small.en")
RATE = 16000
# Words Whisper should expect (it otherwise hears "IP" as "eyes", "Ubuntu" as "oven"...)
HINT = ("Linux, Ubuntu, IP address, SSH, nmap, Wi-Fi, Jetson, Python, terminal, sudo, firewall, port, "
        "network, Wireshark, Kali, CTF, Docker, Git, JARVIS.")


@lru_cache(maxsize=1)
def _model():
    from faster_whisper import WhisperModel   # only loaded if the GPU service is down
    return WhisperModel(MODEL_SIZE, device="cpu", compute_type="int8", cpu_threads=os.cpu_count() or 4)


def _wav(samples: np.ndarray) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


def _gpu(samples: np.ndarray) -> str:
    with httpx.Client(transport=httpx.HTTPTransport(uds=GPU_SOCKET), timeout=30) as c:
        r = c.post("http://localhost/inference", files={"file": ("speech.wav", _wav(samples), "audio/wav")},
                   data={"response_format": "json", "temperature": "0.0", "prompt": HINT})
        r.raise_for_status()
    return r.json().get("text", "")


def _cpu(samples: np.ndarray) -> str:
    segments, _ = _model().transcribe(samples, language="en", vad_filter=True, beam_size=1,
                                      initial_prompt=HINT, condition_on_previous_text=False)
    return " ".join(s.text for s in segments)


def transcribe(audio: bytes) -> str:
    samples = decode_audio(io.BytesIO(audio), sampling_rate=RATE)
    peak = float(np.abs(samples).max()) if samples.size else 0.0
    if peak < 0.003:                                  # nothing but silence
        return ""
    samples = samples * (0.9 / peak)                  # quiet mics: bring speech up to a normal level
    try:
        text = _gpu(samples)
    except httpx.HTTPError:
        text = _cpu(samples)
    return " ".join(text.split())
