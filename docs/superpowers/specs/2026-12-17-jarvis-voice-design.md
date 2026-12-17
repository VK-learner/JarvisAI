# JARVIS voice: Kokoro speech + mic (design)

Approved by the user 2026-12-17 ("go with kokoro and add the mic too").

## Why
The user wants to talk with JARVIS by voice. The earlier voice (Piper + Whisper) was never heard
(headset works: verified with test sounds), so playback must be verified in both the widget and the browser.

## Goals
- Spoken replies with Kokoro (offline, British male voice), target < ~2 s per sentence on the Jetson.
- Mic button: record, auto-stop after a pause, transcribe with faster-whisper (offline), send.
- Speaker toggle; spoken replies off by default; choice remembered.
- Works in the floating widget (WebKitGTK: mic permission + autoplay) and in Firefox.

## Non-goals
- No cloud voices / API keys. No wake word. Code blocks are not read aloud.

## Approaches
1. **Kokoro (chosen)**: natural, offline, free; ~300 MB model; speed must be measured.
2. Piper high-quality voice: faster, more robotic (fallback if Kokoro is too slow).
3. Cloud TTS: best quality but needs keys and costs money.

## Design
- `jarvis/tts.py` (Kokoro via kokoro-onnx), `jarvis/stt.py` (faster-whisper base.en, CPU int8), loaded once.
- `POST /api/tts` (text -> WAV), `POST /api/stt` (audio -> text), size limits, same-origin rule applies.
- Page: mic + speaker buttons; speech per sentence as the reply streams; markdown and code blocks stripped
  from speech ("the code is on screen").
- Widget: allow mic for http://localhost:8000 only; allow audio playback without extra click.

---

# v2: hands-free conversation on the GPU (2026-12-17)

User: "it is still not real time … it should hear me continuously and i should have option to mute mic like
gemini". Chose: "use the gpu, free 3-5 s is fine".

## Goals
- Time from end of speech to JARVIS starting to talk: ~3-5 s (was ~10-12 s), free and offline except the AI.
- Conversation mode: mic stays on; each pause sends what was said; replies are always spoken.
- Mute button (like Gemini Live): stops listening without ending the conversation. End button leaves the mode.
- Talking over JARVIS interrupts it (safe: the user wears headphones, so it can't hear itself).

## Approaches (speech recognition was the bottleneck: ~5-7 s of ~10-12 s)
1. **whisper.cpp built with CUDA (chosen)**: runs small.en on the Orin GPU; CUDA 13.2 + cmake are installed.
   Kept loaded by a local `whisper-server` (127.0.0.1 only) as its own user service.
2. Rebuild CTranslate2 with CUDA for faster-whisper: same result, much longer and more fragile build.
3. Online realtime voice APIs: instant but API key + per-minute cost (rejected by the user).

## Design
- `jarvis-whisper.service` runs whisper.cpp's server with ggml small.en on the GPU; `jarvis/stt.py` posts the WAV
  to it, and falls back to the CPU model if it is not running.
- Kokoro: try onnxruntime with CUDA; keep CPU if no build exists. First spoken chunk is kept short (split a long
  first sentence at a comma) so speech starts sooner.
- Page: mic button starts/ends conversation mode; mute button while live; silence to end a phrase 0.8 s.
