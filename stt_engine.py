"""Speech recognition (microphone -> text)."""

import speech_recognition as sr

_recognizer = sr.Recognizer()


def take_command(timeout=6, phrase_time_limit=8):
    """Listens once and returns recognised text, or '' if nothing usable
    was heard."""
    with sr.Microphone() as source:
        _recognizer.adjust_for_ambient_noise(source, duration=0.5)
        print("Listening...")
        try:
            audio = _recognizer.listen(source, timeout=timeout, phrase_time_limit=phrase_time_limit)
        except sr.WaitTimeoutError:
            return ""

    try:
        print("Recognizing...")
        query = _recognizer.recognize_google(audio, language='en-in')
        print(f"User said: {query}")
        return query
    except sr.UnknownValueError:
        return ""
    except sr.RequestError:
        from tts_engine import say
        say("Speech service is unavailable right now.")
        return ""
