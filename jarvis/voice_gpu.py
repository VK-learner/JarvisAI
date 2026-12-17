"""JARVIS voice on the GPU: Kokoro (PyTorch, CUDA), British male "George", served on 127.0.0.1:8179.

Runs as the `jarvis-voice` user service from its own environment (~/src/jarvis-voice-gpu: PyTorch for CUDA 13,
~5 GB), so the main JARVIS environment stays small. jarvis/tts.py uses it and falls back to the CPU if it is down.
Measured on the Orin Nano: 6 words in ~0.35 s, 17 words in ~0.5 s (the CPU took 1.2-2.4 s and 4-5 s).

POST /tts  {"text": "..."}  ->  audio/wav (24 kHz, 16-bit mono)
"""
import io
import json
import os
import threading
import warnings
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

warnings.filterwarnings("ignore")
import numpy as np  # noqa: E402
import torch  # noqa: E402
from kokoro import KPipeline  # noqa: E402

VOICE = os.environ.get("JARVIS_VOICE", "bm_george")
SPEED = float(os.environ.get("JARVIS_VOICE_SPEED", "1.05"))
PORT = int(os.environ.get("JARVIS_VOICE_PORT", "8179"))
MAX_CHARS = 1000
RATE = 24000

pipeline = KPipeline(lang_code="b", repo_id="hexgrad/Kokoro-82M", device="cuda")   # b = British English
lock = threading.Lock()


def synthesize(text: str) -> bytes:
    with lock, torch.inference_mode():
        parts = [a.cpu().numpy() if hasattr(a, "cpu") else np.asarray(a)
                 for _, _, a in pipeline(text, voice=VOICE, speed=SPEED) if a is not None]
    audio = np.concatenate(parts) if parts else np.zeros(1, dtype=np.float32)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/tts":
            return self.send_error(404)
        size = int(self.headers.get("Content-Length") or 0)
        try:
            text = json.loads(self.rfile.read(min(size, 64 * 1024)))["text"]
        except (ValueError, KeyError, TypeError):
            return self.send_error(400, "expected JSON {\"text\": ...}")
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_CHARS:
            return self.send_error(400, "text must be 1-1000 characters")
        data = synthesize(text)
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):   # quiet: no request lines (they'd hold what was said)
        pass


if __name__ == "__main__":
    synthesize("Ready.")             # warm up the GPU
    print(f"JARVIS voice on the GPU: http://127.0.0.1:{PORT}/tts ({VOICE})", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
