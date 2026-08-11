"""
Central configuration for Jarvis.
Edit paths / dicts / tuning values here — you shouldn't need to touch
any other file to customise Jarvis for your machine.
"""

# ---------------------------------------------------------------------
# Local files
# ---------------------------------------------------------------------
MUSIC_PATH = r'C:\Users\vaibh\Downloads\SlavaFunk.mp3'

# ---------------------------------------------------------------------
# Websites Jarvis can open by name: "open <key>"
# ---------------------------------------------------------------------
SITES = {
    "youtube": "https://www.youtube.com",
    "wikipedia": "https://www.wikipedia.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "github": "https://www.github.com",
}

# ---------------------------------------------------------------------
# Apps Jarvis can open/close by name: "open <key>" / "close <key>"
# "open": what to hand to os.startfile / os.system to launch it
# "process": the exe name taskkill uses to close it
# "is_shell": set True if "open" is a full shell command (e.g. camera)
# ---------------------------------------------------------------------
APPS = {
    "chrome": {"open": "chrome.exe", "process": "chrome.exe"},
    "notepad": {"open": "notepad.exe", "process": "notepad.exe"},
    "calculator": {"open": "calc.exe", "process": "CalculatorApp.exe"},
    "paint": {"open": "mspaint.exe", "process": "mspaint.exe"},
    "camera": {"open": "start microsoft.windows.camera:", "process": "WindowsCamera.exe", "is_shell": True},
}

# ---------------------------------------------------------------------
# Gesture volume control tuning (pinch distance in px -> volume)
# ---------------------------------------------------------------------
HAND_RANGE = [50, 300]
WCAM, HCAM = 640, 480

# ---------------------------------------------------------------------
# Virtual mouse tuning
# ---------------------------------------------------------------------
FRAME_R = 150
SMOOTHENING = 4
NUDGE_SPEED = 15
DIR_MARGIN = 25
CLICK_COOLDOWN = 0.5

# ---------------------------------------------------------------------
# Gemini
# ---------------------------------------------------------------------
GEMINI_MODEL = "gemini-2.5-flash"
# Keep spoken replies short — Jarvis can't hear you while it's talking
# (see tts_engine.py), so shorter answers mean less waiting.
GEMINI_MAX_WORDS = 60
