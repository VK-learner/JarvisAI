"""Speech to text with faster-whisper (offline, CPU int8; Whisper has no GPU build for this Jetson).

"small.en" plus a list of technical words: tested on a real recording from the headset mic, "base.en" heard
"How do I check my IP address in Ubuntu?" as "I hope you like, check my ideas in the"; this setup got it
right. Cost: ~4.7 s per question instead of ~2 s.
"""
import io
import os
from functools import lru_cache

import numpy as np
from faster_whisper import WhisperModel
from faster_whisper.audio import decode_audio

MODEL_SIZE = os.environ.get("JARVIS_WHISPER", "small.en")
RATE = 16000
# Words Whisper should expect (it otherwise hears "IP" as "eyes", "Ubuntu" as "oven"...)
HINT = ("Linux, Ubuntu, IP address, SSH, nmap, Wi-Fi, Jetson, Python, terminal, sudo, firewall, port, "
        "network, Wireshark, Kali, CTF, Docker, Git, JARVIS.")


@lru_cache(maxsize=1)
def _model() -> WhisperModel:
    return WhisperModel(MODEL_SIZE, device="cpu", compute_type="int8", cpu_threads=os.cpu_count() or 4)


def transcribe(audio: bytes) -> str:
    samples = decode_audio(io.BytesIO(audio), sampling_rate=RATE)
    peak = float(np.abs(samples).max()) if samples.size else 0.0
    if peak < 0.003:                                  # nothing but silence
        return ""
    samples = samples * (0.9 / peak)                  # quiet mics: bring speech up to a normal level
    segments, _ = _model().transcribe(samples, language="en", vad_filter=True, beam_size=1,
                                      initial_prompt=HINT, condition_on_previous_text=False)
    return " ".join(s.text.strip() for s in segments).strip()
