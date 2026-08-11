"""
Jarvis — entry point.

Run this file: python Jarvis.py

Make sure HandTrackingModule.py and hand_landmarker.task sit in this same
folder, and that a .env file here contains:
    GEMINI_API_KEY=your_key_here
"""

from dotenv import load_dotenv
load_dotenv()

from tts_engine import say
from stt_engine import take_command
from command_router import handle_command
from gesture_features import camera_manager


def main():
    say("Hello, I am Jarvis")
    running = True
    try:
        while running:
            query = take_command()
            if not query:
                continue
            running = handle_command(query)
    except KeyboardInterrupt:
        pass
    finally:
        camera_manager.stop_current()


if __name__ == "__main__":
    main()
