# JARVIS local assistant – design (approved 2026-12-17)

## Intent
A local, private JARVIS on the Jetson Orin Nano Super (8 GB shared RAM). Talk by voice or type, like ChatGPT/Gemini. Animated blue ring shows state. Later: a face avatar.

## Goals
- Runs fully offline on the Jetson, smooth responses.
- Text chat + mic input; spoken replies.
- Blue ring: idle (dim), thinking (spin), speaking (pulse with audio).

## Non-goals (for now)
- Face/avatar, wake word, internet tools, memory across sessions.

## Constraints
- 8 GB RAM shared CPU/GPU; ~1.2 GB free with PyCharm/Firefox open. Models must be <=4B.
- No passwordless sudo: user runs sudo commands.
- Record every install in ~/jetson-notes.md.

## Approaches
1. Local web app (FastAPI + HTML/JS ring) – PICKED: easy, good looking, can host avatar later.
2. Desktop window (PyQt/Tk) – harder to make pretty, no reuse for avatar.
3. Terminal only – no ring, not what user wants.

## Decided
- Brain: Ollama, qwen3:4b (fallback llama3.2:3b).
- Listen: faster-whisper "base" (CPU int8).
- Speak: Piper TTS, en_GB male voice.
- App: main.py serves http://localhost:8000.

## Left to builder
- Exact streaming protocol, ring visuals, file layout.
