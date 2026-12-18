# JARVIS

A personal technical assistant for the Jetson Orin Nano. Ask it about coding, networking, cybersecurity and
ethical hacking, or Linux and Ubuntu, by typing or by talking. It answers in text and out loud in a British
voice ("George"). It lives as a small floating icon on the desktop and starts by itself at login.

- **Brains:** Claude (Haiku, Sonnet, Opus) through the Claude Code CLI, and Gemini through the Antigravity CLI.
  No API keys: each CLI uses its own saved login (your Claude plan, your Google AI Pro plan).
- **Ears and voice:** offline, on the Jetson's GPU (Whisper for speech recognition, Kokoro for the voice).
- **Attachments:** the **+** button adds pictures, files (PDF, code, logs, text) or a voice message, and
  chooses folders JARVIS may work in.
- **Your files and device:** inside the folders you chose, JARVIS can list, search and read files, and (after
  you press **Yes** on a card) rename, move, copy, delete (to the Trash) and write them. It can show device
  info (temperatures, memory, disk, GPU) and check for and start system updates. The AIs never run anything
  themselves: they ask JARVIS's server for an action, and the server checks it (see Safety).

## Using it

1. Log in to the Jetson. After a few seconds a glowing ring appears on the desktop. Click it to open the chat
   box. (Or open http://localhost:8000 in a browser on the Jetson.)
2. Type a question and press **Enter**, or press the **mic** to start a conversation.

| Control | What it does |
|---|---|
| **+** | **Image** / **File**: attach from the computer you're using (Windows or the Jetson; also paste or drop a picture). **Folder**: choose folders on the Jetson JARVIS may work in. **Voice message**: record; the words appear in the box and you press Send |
| Model picker | **Auto** (default) picks per question; or choose Claude Haiku / Sonnet / Opus, Gemini 4 (fast / normal / deep) |
| Mic | Conversation mode: the mic stays on; each pause sends what you said and JARVIS answers aloud. Talk over JARVIS to interrupt it. Press again to end |
| Mute | (appears in conversation mode) mic off without ending the conversation |
| Speaker | Also speak answers to typed questions (off by default) |
| Send / Stop | Stop cuts off the reply and the voice |
| Title bar | **Minimize** (back to the icon), **Full screen** / **Small box**, **Quit**. Right-click the icon or title bar for all options |

**Auto** chooses instantly from the question's words and length (no extra AI call):

| Question | Model |
|---|---|
| short, or asked by voice | Claude Haiku (fastest) |
| normal technical question | Claude Sonnet |
| "design", "in depth", "compare"…, or a long paste | Claude Opus |
| "latest", "news", "CVE", a year… (needs recent info) | Gemini (can search the web) |

### Files, device info and updates

1. Press **+ → Folder**, open a folder (e.g. Pictures) and press **Allow this folder**. Remove folders in the same
   window.
2. Ask in plain words: "what's in Pictures?", "find my screenshots from last week", "delete old.png",
   "rename notes.txt to todo.txt", "how hot is the Jetson?", "how much disk is free?", "update the system".
3. Looking (list, search, read, device info, check updates) happens straight away; you see a ✓ line for each.
4. Every change shows a card: **Yes** does it, **No** cancels. Delete moves to the Trash (restore it from the
   Files app). Writing over a file puts the old copy in the Trash.
5. **System update** opens a terminal on the Jetson's screen running `sudo apt update && sudo apt upgrade`;
   type your password there. It only works when you are at the Jetson (refused from other devices).

Pictures, PDFs, attached files and action results always go to Claude (Sonnet if Gemini was chosen): Gemini can search
the web, so a file's text could trick it into searching with your data in the query.

When an answer is spoken, each sentence appears on screen as it is said. Code blocks appear at once and are
not read out ("The code is on screen").

Speed on the Orin Nano: a typed question is spoken after about 3.7 s; by voice add about 1.5 s for your pause
and speech recognition. Most of the wait is the AI starting its answer.

### From your other devices (Tailscale)

With Tailscale on the Jetson and your Windows PC or phone, JARVIS can be opened at
`https://<jetson-name>.<tailnet>.ts.net` (the full page, including the mic and voice: it is HTTPS).
One-time setup on the Jetson: enable Serve and HTTPS for the tailnet in the Tailscale admin, then
`sudo tailscale serve --bg --yes 8001`. Port 8001 is a separate door used only by Tailscale Serve: there
JARVIS always requires the Tailscale account that owns the Jetson (Serve adds a `Tailscale-User-Login`
header; see `jarvis/tailnet.py`). Port 8000 is for the Jetson itself and refuses forwarded requests. Turn it off with
`sudo tailscale serve --https=443 off`.

## How it is built

```
 floating icon / chat box (GTK + WebKit)      browser (http://localhost:8000)
                 \                               /
                  web page: web/  (chat, Markdown, voice.js: mic + speech playback)
                                  |
             jarvis.service: main.py (FastAPI, 127.0.0.1:8000)
            /                     |                         \
   jarvis/llm.py           jarvis/stt.py                jarvis/tts.py
   claude / agy CLIs      jarvis-whisper.service       jarvis-voice.service
   (no tools of their own) whisper.cpp small.en, GPU   Kokoro "George", PyTorch GPU
   jarvis/actions.py -> files.py (chosen folders), device.py (info, updates)
                          (private Unix socket)        (private Unix socket)
                          (falls back to CPU)          (falls back to CPU)
```

| Path | What it is |
|---|---|
| `main.py` | Web server: page, `/api/chat` (streams the reply and action events), `/api/action` (Yes/No), `/api/folders`, `/api/browse`, `/api/models`, `/api/stt`, `/api/tts` |
| `jarvis/llm.py` | Runs the Claude / Gemini CLIs with no tools; `SYSTEM_PROMPT`; `pick_model` (Auto); pictures/PDFs to Claude |
| `jarvis/actions.py` | The action list the AI may ask for, the tag filter, Yes/No cards |
| `jarvis/files.py` | File actions, only inside the chosen folders (`~/.config/jarvis/folders.json`) |
| `jarvis/device.py` | Device info, waiting updates, opening the update terminal |
| `jarvis/attach.py` | Checks attachments (pictures, PDFs, text files) |
| `jarvis/stt.py` | Speech to text: GPU service first, faster-whisper on the CPU as fallback |
| `jarvis/tts.py` | Text to speech: GPU service first, kokoro-onnx on the CPU as fallback |
| `jarvis/voice_gpu.py` | The GPU voice service (runs from `~/src/jarvis-voice-gpu`) |
| `web/` | The page: `app.js` (chat, conversation mode), `voice.js` (mic, speech), `markdown.js`, `ring.js` |
| `desktop/` | Floating widget, systemd user services, `install.sh` |
| `scripts/` | `get_models.sh`, `build_whisper_gpu.sh`, `setup_voice_gpu.sh` |
| `tests/` | `pytest` tests |
| `docs/superpowers/` | Design notes and plans |

### Safety

- The server listens on 127.0.0.1 only. Port 8000 (this Jetson) accepts only `localhost` host names; port 8001
  (Tailscale Serve only) always requires the owner's Tailscale account. POSTs from other websites are refused
  (Origin check).
- File and device actions: the AI only writes a request tag; JARVIS's server runs it. Paths must be inside a
  chosen folder after following links; hidden files (`.ssh`, `.config`...) are never touched; a chosen folder
  itself can't be moved or deleted. Every change needs **Yes** on its card (cards work once, expire after
  30 min). Delete = Trash. The system update needs your sudo password in a terminal on the Jetson. Note:
  anyone who can use JARVIS (this Jetson, or your Tailscale account) can approve changes in the chosen folders.
- Claude runs with `--tools ""`, no MCP servers, no settings, no slash commands; the conversation is sent as a
  labelled transcript on stdin.
- Gemini (Antigravity) runs sandboxed with every tool denied except web search; the prompt goes on stdin.
- The GPU speech and voice services listen on Unix sockets in `$XDG_RUNTIME_DIR` (mode 0700), not on network
  ports: web pages can't reach them and other accounts can't connect.
- The widget allows the microphone only for JARVIS's own page. Recordings are not saved.

## Setting it up (on a fresh Jetson)

Needs: Ubuntu 24.04 arm64 (JetPack 7, CUDA 13), Python 3.12, `claude` logged in (`claude`), optionally `agy`
logged in (`agy login --no-browser`), GNOME on X11 for the floating icon.

```bash
cd ~/VK/JARVIS
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
scripts/get_models.sh            # CPU voice model (fallback), ~120 MB
scripts/build_whisper_gpu.sh     # GPU speech recognition, ~1 h build
scripts/setup_voice_gpu.sh       # GPU voice: PyTorch for CUDA 13, ~5 GB
desktop/install.sh               # services + floating icon at login
```

Tests: `.venv/bin/pytest -q`

## When something is wrong

| Problem | Check / fix |
|---|---|
| Page doesn't load | `systemctl --user status jarvis` · restart: `systemctl --user restart jarvis` |
| "Can't start the Claude CLI" / "Not logged in" | run `claude` in a terminal and log in |
| Gemini fails | `agy login --no-browser`; limits: `agy usage` |
| Mic: slow or wrong words | `systemctl --user status jarvis-whisper` (GPU); log: `journalctl --user -u jarvis-whisper -n 30` |
| Voice slow, or gaps between sentences | `systemctl --user status jarvis-voice` (GPU); log: `journalctl --user -u jarvis-voice -n 30` |
| No sound | Settings → Sound: output = USB headset. Test: `paplay /usr/share/sounds/freedesktop/stereo/audio-channel-front-center.oga` |
| Icon missing | open **JARVIS** from the app menu, or `/usr/bin/python3 ~/VK/JARVIS/desktop/jarvis_widget.py &` |
| JARVIS says a file is "outside your chosen folders" | **+ → Folder** and allow that folder. List: `cat ~/.config/jarvis/folders.json` |
| Deleted something by mistake | Files app → Trash → Restore (or `gio trash --list`) |
| Update terminal doesn't open | run it yourself: `sudo apt update && sudo apt upgrade` |
| Server log | `journalctl --user -u jarvis -n 50 --no-pager` |

Settings (add `Environment=NAME=value` to `~/.config/systemd/user/jarvis.service`, then
`systemctl --user daemon-reload && systemctl --user restart jarvis`):
`JARVIS_MODEL` (default model, `auto`), `JARVIS_WHISPER` (CPU fallback model, `small.en`). The voice
(`JARVIS_VOICE`, e.g. `bm_lewis`) is set in `jarvis-voice.service` and `jarvis.service`.
