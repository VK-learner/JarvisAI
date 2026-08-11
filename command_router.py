"""
Parses recognised speech and dispatches to the right action.

Tracks `last_opened` so a bare "close" / "close it" / "close that" knows
what to close, even if you didn't name it again.
"""

import datetime
import os
import urllib.parse
import webbrowser

import pyautogui

from config import SITES, APPS, MUSIC_PATH
from tts_engine import say
from ai_chat import chat_with_gemini
from volume_control import nudge_system_volume, mute_system
from app_control import open_app, close_app
from youtube_control import youtube_search_and_play
from gesture_features import camera_manager

# ---------------------------------------------------------------------
# State: what did Jarvis most recently open?
# ---------------------------------------------------------------------
last_opened = {"kind": None, "name": None}


def _set_last_opened(kind, name):
    last_opened["kind"] = kind
    last_opened["name"] = name


# ---------------------------------------------------------------------
# YouTube query extraction
# ---------------------------------------------------------------------
YOUTUBE_FILLER_WORDS = {
    "search", "for", "on", "in", "please", "youtube", "play", "find",
    "of", "video", "videos", "me", "a", "an", "some", "open", "and", "up",
}


def _extract_youtube_query(q):
    words = q.split()
    filtered = [w for w in words if w not in YOUTUBE_FILLER_WORDS]
    return " ".join(filtered).strip()


# ---------------------------------------------------------------------
# Close handling — "close chrome", "close youtube", or bare "close"
# ---------------------------------------------------------------------
def _close_target(target):
    if target is None:
        target = last_opened.get("name")
        kind = last_opened.get("kind")
    else:
        if target in APPS:
            kind = "app"
        elif target in SITES or target in (
            "youtube", "video", "tab", "web", "website", "page",
            "browser", "browser tab",
        ):
            kind = "site"
        elif last_opened.get("name") and last_opened["name"].lower() == target:
            kind = last_opened.get("kind")
        else:
            kind = None

    if kind == "app" and target in APPS:
        say(f"Closing {target} sir")
        close_app(target)
    elif kind == "site":
        say("Closing it sir")
        pyautogui.hotkey('ctrl', 'w')
    else:
        say("Sorry sir, I don't know how to close that yet.")

    _set_last_opened(None, None)


# ---------------------------------------------------------------------
# Main dispatcher — returns False to end the program
# ---------------------------------------------------------------------
def handle_command(query):
    q = query.lower().strip()
    if not q:
        return True

    # ---- Exit ----
    if any(w in q for w in ("exit", "quit", "goodbye", "bye")):
        say("Goodbye sir")
        return False

    # ---- Virtual mouse toggle ----
    if "virtual mouse" in q:
        if any(w in q for w in ("off", "stop", "disable")):
            camera_manager.stop_current()
            say("Virtual mouse switched off")
        else:
            camera_manager.start_mouse()
            say("Virtual mouse switched on")
        return True

    # ---- Gesture volume control toggle ----
    if "volume control" in q or "hand volume" in q or "gesture volume" in q:
        if any(w in q for w in ("off", "stop", "disable")):
            camera_manager.stop_current()
            say("Hand volume control switched off")
        else:
            camera_manager.start_volume()
            say("Hand volume control switched on, pinch your fingers to adjust")
        return True

    # ---- Direct voice volume commands ----
    if "unmute" in q:
        mute_system(False)
        say("Unmuted")
        return True
    if "mute" in q:
        mute_system(True)
        say("Muted")
        return True
    if "volume up" in q:
        nudge_system_volume(4.0)
        return True
    if "volume down" in q:
        nudge_system_volume(-4.0)
        return True

    # ---- Pause media ----
    if "pause" in q:
        pyautogui.press('space')
        say("Paused")
        return True

    # ---- Play local music ----
    if "play music" in q:
        say("Playing music sir")
        os.startfile(MUSIC_PATH)
        _set_last_opened("app", "music")
        return True

    # ---- YouTube: bare "open youtube" OR "search/play X on/in youtube" ----
    if "youtube" in q:
        if q.strip() in ("open youtube", "youtube", "launch youtube"):
            say("Opening youtube sir")
            webbrowser.open(SITES["youtube"])
            _set_last_opened("site", "youtube")
            return True

        topic = _extract_youtube_query(q)
        if topic:
            say(f"Searching YouTube for {topic}")
            found = youtube_search_and_play(topic)
            if found:
                _set_last_opened("site", "youtube")
            else:
                say("I could not find anything on YouTube for that")
            return True

    # ---- Resume media (bare "play" / "resume") ----
    if q == "play" or q.startswith("play video") or q.startswith("resume"):
        pyautogui.press('space')
        say("Resumed")
        return True

    # ---- Generic browser search: "search <x>" -> Google ----
    if q.startswith("search "):
        topic = q[len("search "):].strip()
        for filler in (" on google", " in google", " on the browser", " in the browser"):
            topic = topic.replace(filler, "")
        topic = topic.strip()
        if topic:
            say(f"Searching Google for {topic}")
            webbrowser.open(f"https://www.google.com/search?q={urllib.parse.quote(topic)}")
            _set_last_opened("site", "google search")
            return True

    # ---- Open a folder ----
    if q.startswith("open folder "):
        path = query[len("open folder "):].strip()
        if os.path.isdir(path):
            say("Opening folder sir")
            os.startfile(path)
            _set_last_opened("other", path)
        else:
            say("I could not find that folder")
        return True

    # ---- Open site / app / file / fallback search ----
    if q.startswith("open "):
        raw_target = query[len("open "):].strip()
        target = q.replace("open ", "", 1).strip()

        if target in SITES:
            say(f"Opening {target} sir")
            webbrowser.open(SITES[target])
            _set_last_opened("site", target)
        elif target in APPS:
            say(f"Opening {target} sir")
            open_app(target)
            _set_last_opened("app", target)
        elif os.path.exists(raw_target):
            say("Opening it sir")
            os.startfile(raw_target)
            _set_last_opened("other", raw_target)
        elif "." in target and " " not in target:
            url = raw_target if raw_target.startswith("http") else f"https://{raw_target}"
            say(f"Opening {target} sir")
            webbrowser.open(url)
            _set_last_opened("site", target)
        else:
            say(f"Searching Google for {target}")
            webbrowser.open(f"https://www.google.com/search?q={urllib.parse.quote(target)}")
            _set_last_opened("site", "google search")
        return True

    # ---- Close app / tab / whatever was last opened ----
    if q.startswith("close ") or q.strip() in ("close", "close it", "close that"):
        if q.strip() in ("close", "close it", "close that"):
            _close_target(None)
        else:
            _close_target(q.replace("close ", "", 1).strip())
        return True

    # ---- Time ----
    if "the time" in q:
        now = datetime.datetime.now()
        say(f"Sir, the time is {now.strftime('%H')} bajke {now.strftime('%M')} minutes")
        return True

    # ---- Fallback: Gemini ----
    try:
        reply = chat_with_gemini(query)
        print("Gemini:", reply)
        say(reply)
    except Exception as e:
        print(f"[Gemini error]: {e}")
        say("Sorry, I could not reach my brain right now.")
    return True
