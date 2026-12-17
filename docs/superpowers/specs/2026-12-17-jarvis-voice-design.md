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
