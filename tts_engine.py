"""
Text-to-speech.

NOTE on "Jarvis talks then listens, never both at once":
This is intentional, not a bug. The microphone is only opened *after*
speaker.Speak() returns. If we listened while speaking, Jarvis would pick
up its own voice through the speakers/mic and misfire commands (there's no
echo cancellation in this simple setup). Two practical mitigations:
  1. Keep replies short (see config.GEMINI_MAX_WORDS).
  2. Use headphones instead of speakers, so the mic never picks up Jarvis's
     own voice — then you could enable simultaneous listen+speak if wanted.
"""

import win32com.client

_speaker = win32com.client.Dispatch('SAPI.SpVoice')


def say(text):
    print(f"Jarvis: {text}")
    _speaker.Speak(text)
