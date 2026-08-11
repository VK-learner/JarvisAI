<<<<<<< HEAD
# Jarvis

## File layout

```
Jarvis.py              entry point — run this
config.py               all editable settings (paths, site/app dicts, tuning)
tts_engine.py            speak()
stt_engine.py            take_command() — mic -> text
ai_chat.py               Gemini fallback for open-ended questions
volume_control.py        direct voice volume commands (mute/up/down)
app_control.py           open_app() / close_app()
youtube_control.py       youtube_search_and_play()
gesture_features.py      CameraFeatureManager — virtual mouse + gesture volume
command_router.py        parses your speech and decides what to do
HandTrackingModule.py    (your existing module — must sit here)
hand_landmarker.task     (your existing model file — must sit here)
requirements.txt
.env                     GEMINI_API_KEY=... (you create this)
```

## Setup

```powershell
pip install -r requirements.txt
```

If `PyAudio` fails to build, see the earlier troubleshooting notes (pipwin,
or a prebuilt wheel for your Python version).

Create `.env` next to `Jarvis.py`:
```
GEMINI_API_KEY=your_key_here
```

Edit `config.py` for your machine — `MUSIC_PATH`, and any entries in `APPS`
that aren't already on your system `PATH`.

## Run

```powershell
python Jarvis.py
```

## What changed from the single-file version

1. **Talk-then-listen behaviour** — this is intentional (mic only opens
   after speech finishes, to avoid Jarvis hearing its own voice). Gemini
   replies are now capped at ~60 words (`config.GEMINI_MAX_WORDS`) so the
   wait is shorter. For true simultaneous listen+speak you'd need
   headphones + an echo-cancelling setup, which is a bigger change — ask
   if you want that built out.
2. **YouTube search** — now matches many more phrasings ("search X on
   youtube", "play X in youtube", "youtube search X", etc.) via a
   filler-word stripper in `command_router._extract_youtube_query`.
3. **Generic "search X"** — now goes straight to Google instead of falling
   through to the Gemini chatbot (which was improvising a clarifying
   question).
4. **"Close" / "close it" / "close that"** — closes whatever Jarvis most
   recently opened, tracked in `command_router.last_opened`. Naming a
   specific app/site still works too ("close chrome").

## Commands reference

| Say | Does |
|---|---|
| "open youtube" / "open chrome" / "open notepad" | opens site/app |
| "open folder C:\path\to\folder" | opens that folder |
| "search cats" | Google search |
| "search cats on youtube" / "play cats on youtube" | YouTube search & play |
| "pause" / "play" / "resume" | sends spacebar to focused window |
| "mute" / "unmute" / "volume up" / "volume down" | direct volume control |
| "hand volume control on/off" | gesture pinch-to-adjust volume |
| "switch on/off virtual mouse" | hand-gesture mouse control |
| "close" / "close it" | closes whatever was last opened |
| "close chrome" | closes a specific named app |
| "bye" / "exit" / "quit" / "goodbye" | shuts Jarvis down |
| anything else | answered by Gemini |
=======
# 🤖 JarvisAI

> A personal AI desktop assistant powered by **Gemini 2.5 Flash** — goes far beyond basic voice commands to deliver intelligent, context-aware responses.

<p align="center">
  <img src="jarvis-screenshot.png" width="700" alt="JarvisAI demo"/>
</p>

---

## 💡 What it does

JarvisAI is a fully functional AI desktop assistant built with Python. Unlike simple voice assistants that match keywords, JarvisAI uses Google's **Gemini 2.5 Flash API** to understand complex natural language — so you can have real conversations with it, ask follow-up questions, and get intelligent answers.

**Key capabilities:**
- 🎙️ Voice recognition — speak naturally, no rigid commands needed
- 🧠 Powered by Gemini 2.5 Flash for context-aware reasoning
- 🖥️ Desktop automation — open apps, search the web, run tasks
- 💬 Natural language understanding — ask anything, get intelligent answers

---

## 🛠 Tech Stack

| Layer | Technology |
|---|---|
| Language | Python 3 |
| AI Model | Google Gemini 2.5 Flash API |
| Voice Input | SpeechRecognition library |
| Text-to-Speech | pyttsx3 / gTTS |
| Automation | Automation libraries (subprocess, webbrowser, os) |

---

## 🚀 Getting Started

### Prerequisites
- Python 3.8 or higher
- A Google Gemini API key (free at [aistudio.google.com](https://aistudio.google.com))

### Installation

```bash
# 1. Clone the repository
git clone https://github.com/VK-learner/JarvisAI.git
cd JarvisAI

# 2. Install dependencies
pip install -r requirements.txt

# 3. Add your Gemini API key
# Open the main file and replace YOUR_API_KEY with your actual key

# 4. Run JarvisAI
python main.py
```

---

## 📁 Project Structure

```
JarvisAI/
├── main.py            # Entry point — starts the assistant
├── gemini_api.py      # Gemini API integration & response handling
├── voice.py           # Speech recognition & text-to-speech
├── commands.py        # Desktop automation commands
├── requirements.txt   # Python dependencies
├── screenshot.png     # Demo screenshot
└── README.md
```

---

## 🔍 How it works

1. **You speak** → Microphone captures your voice
2. **Speech recognition** converts it to text
3. **Gemini 2.5 Flash** processes your query with full context
4. **JarvisAI responds** — both speaks and displays the answer
5. **Automation triggers** if you asked to open an app, search, etc.

---

## 🌱 What I learned

- Integrating LLM APIs (Gemini) into real Python applications
- Handling real-time audio input with `SpeechRecognition`
- Building context-aware conversation loops beyond simple if/else commands
- The difference between rule-based and AI-driven assistants

---

## 🗺 Roadmap

- [ ] Add a GUI interface (Tkinter or PyQt)
- [ ] Persistent conversation memory across sessions
- [ ] Schedule reminders and calendar integration
- [ ] WhatsApp / email automation

---

## 📜 License

MIT License — feel free to use and modify.

---

*Built by [Vaibhav Kulkarni](https://github.com/VK-learner) · [LinkedIn](https://www.linkedin.com/in/vaibhav-kulkarni-b223b7268)*
>>>>>>> 1ccc92dc231cc6fee2208a73f1503aeeb576a9cd
