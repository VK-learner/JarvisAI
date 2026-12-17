# JARVIS Local Assistant Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Local voice + text JARVIS on the Jetson with a chat UI and an animated blue ring.

**Architecture:** `main.py` runs a FastAPI server on localhost:8000. It streams LLM replies from Ollama, transcribes mic audio with faster-whisper, and speaks with Piper. A static web page (web/) shows the chat and a canvas ring driven by app state and audio level.

**Tech Stack:** Python 3.12 (.venv), FastAPI, uvicorn, httpx, faster-whisper, piper-tts, Ollama, plain HTML/CSS/JS, pytest.

**Spec:** docs/superpowers/specs/2026-12-17-jarvis-local-assistant-design.md

## Global Constraints
- Fully offline after install. Bind to 127.0.0.1:8000.
- Model `qwen3:4b` with `think: false`; fallback `llama3.2:3b` via env `JARVIS_MODEL`.
- Whisper model `base`, device `cpu`, compute_type `int8`, loaded once, lazily.
- Piper voice `en_GB-alan-medium`, stored in `models/piper/`.
- No sudo from Claude; user runs sudo commands. Log installs in ~/jetson-notes.md.

## Review Focus
1. Ollama not running → UI shows "Brain offline: run `ollama serve`", no crash. (Task 2 test)
2. Empty/whitespace text input or silent recording → ignored, no LLM call. (Tasks 2, 3 tests)
3. Mic permission denied in browser → message in chat, typing still works. (Task 5 manual check)
4. Long replies → TTS split by sentence so speech starts fast. (Task 3 test `split_sentences`)
5. Low RAM → model unload after 5 min idle (`keep_alive: "5m"`). (Task 2 test asserts payload)

---

### Task 1: Install engines (Ollama, models, Python deps)
**Files:** Create `requirements.txt`, `scripts/get_models.sh`
- [ ] Step 1: User runs `curl -fsSL https://ollama.com/install.sh | sh`; verify `ollama --version` and `systemctl is-active ollama` → active.
- [ ] Step 2: `ollama pull qwen3:4b`; verify `ollama run qwen3:4b "say hi" --think=false` replies.
- [ ] Step 3: requirements.txt: fastapi, uvicorn[standard], httpx, python-multipart, faster-whisper, piper-tts, pytest. `pip install -r requirements.txt` in .venv.
- [ ] Step 4: scripts/get_models.sh downloads en_GB-alan-medium .onnx + .json from rhasspy/piper-voices (HF) into models/piper/. Run it; verify files exist.
- [ ] Step 5: Update ~/jetson-notes.md; commit.

### Task 2: LLM client — `jarvis/llm.py`
**Produces:** `async def stream_chat(messages: list[dict], model: str | None = None) -> AsyncIterator[str]`; raises `BrainOffline` if Ollama unreachable.
- [ ] Tests `tests/test_llm.py` (httpx.MockTransport): yields tokens in order from NDJSON; payload has `think: False`, `stream: True`, `keep_alive: "5m"`, system prompt first; connection error → `BrainOffline`.
- [ ] Implement with httpx.AsyncClient POST http://127.0.0.1:11434/api/chat. System prompt: "You are JARVIS, a calm, witty British AI assistant. Keep answers short and spoken-friendly."
- [ ] pytest passes; commit.

### Task 3: Voice — `jarvis/stt.py`, `jarvis/tts.py`
**Produces:** `transcribe(audio: bytes) -> str` (accepts webm/wav); `synthesize(text: str) -> bytes` (WAV); `split_sentences(text: str) -> list[str]`.
- [ ] Tests: split_sentences("Hi. How are you? Fine!") == ["Hi.", "How are you?", "Fine!"]; synthesize("Hello") returns bytes starting with b"RIFF"; transcribe(synthesize("hello world")).lower() contains "hello"; transcribe(silence wav) == "".
- [ ] Implement (faster-whisper with vad_filter=True; piper PiperVoice.load).
- [ ] pytest passes; commit.

### Task 4: Server — `main.py`
**Consumes:** Tasks 2–3. **Produces:** `GET /` (web/index.html), `/static/*`, `POST /api/chat` {messages} → text/plain token stream, `POST /api/stt` (multipart `audio`) → {text}, `POST /api/tts` {text} → audio/wav.
- [ ] Tests `tests/test_server.py` with TestClient + monkeypatched fakes: chat streams tokens; empty last message → 400; BrainOffline → 503 with "Brain offline" text; tts returns audio/wav.
- [ ] Implement; `python main.py` runs uvicorn on 127.0.0.1:8000.
- [ ] pytest passes; commit.

### Task 5: UI — `web/index.html`, `web/style.css`, `web/app.js`, `web/ring.js`
- [ ] Dark ChatGPT-like layout: ring canvas on top, messages, input box + Send + mic button (Enter sends).
- [ ] ring.js `setState("idle"|"listening"|"thinking"|"speaking")`, `setLevel(0..1)`: glowing cyan-blue rings; idle dim breathe, listening bright, thinking rotating arcs, speaking radius pulses with level from WebAudio AnalyserNode on TTS playback.
- [ ] app.js: stream /api/chat into bubble; queue sentences to /api/tts and play in order; mic via MediaRecorder → /api/stt → send; show errors in chat.
- [ ] Manual check in browser: type, talk, ring states, mic-denied message. Commit.

### Task 6: Launcher + notes
- [ ] `run_jarvis.sh` (activate .venv, start main.py, open browser). Update ~/jetson-notes.md with check/fix commands. Commit.
