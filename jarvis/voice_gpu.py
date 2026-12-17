"""JARVIS voice on the GPU: Kokoro (PyTorch, CUDA), British male "George", on a private Unix socket.

Runs as the `jarvis-voice` user service from its own environment (~/src/jarvis-voice-gpu: PyTorch for CUDA 13,
~5 GB), so the main JARVIS environment stays small. jarvis/tts.py uses it and falls back to the CPU if it is down.
Measured on the Orin Nano: 6 words in ~0.35 s, 17 words in ~0.5 s (the CPU took 1.2-2.4 s and 4-5 s).

POST /tts  {"text": "..."}  ->  audio/wav (24 kHz, 16-bit mono)

The socket is $XDG_RUNTIME_DIR/jarvis-voice/voice.sock (folder mode 0700): only your own user can connect,
and web pages can't reach it at all (no TCP port, so no cross-site requests or DNS rebinding).
"""
import io
import json
import os
import threading
import warnings
import wave
import socketserver
from http.server import BaseHTTPRequestHandler, HTTPServer

warnings.filterwarnings("ignore")
import numpy as np  # noqa: E402
import torch  # noqa: E402
from kokoro import KPipeline  # noqa: E402

VOICE = os.environ.get("JARVIS_VOICE", "bm_george")
SPEED = float(os.environ.get("JARVIS_VOICE_SPEED", "1.05"))
SOCKET = os.environ.get("JARVIS_VOICE_SOCKET") or os.path.join(
    os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"), "jarvis-voice", "voice.sock")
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
        try:
            size = int(self.headers.get("Content-Length") or -1)
        except ValueError:
            size = -1
        if not 0 < size <= 64 * 1024:
            return self.send_error(400, "bad Content-Length")
        try:
            text = json.loads(self.rfile.read(size))["text"]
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

    def address_string(self):        # Unix sockets have no client address
        return "local"

    def log_message(self, *args):   # quiet: no request lines (they'd hold what was said)
        pass


class UnixHTTPServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer, HTTPServer):
    daemon_threads = True

    def server_bind(self):
        socketserver.UnixStreamServer.server_bind(self)
        os.chmod(self.server_address, 0o600)
        self.server_name, self.server_port = "localhost", 0


if __name__ == "__main__":
    synthesize("Ready.")             # warm up the GPU
    os.makedirs(os.path.dirname(SOCKET), mode=0o700, exist_ok=True)
    if os.path.exists(SOCKET):
        os.unlink(SOCKET)
    print(f"JARVIS voice on the GPU: {SOCKET} ({VOICE})", flush=True)
    UnixHTTPServer(SOCKET, Handler).serve_forever()
