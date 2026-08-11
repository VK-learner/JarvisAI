"""Gemini chat — used as a fallback for anything Jarvis doesn't recognise
as a specific command."""

import os

from google import genai
from google.genai import types

from config import GEMINI_MODEL, GEMINI_MAX_WORDS

_client = None


def _get_client():
    global _client
    if _client is None:
        _client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    return _client


def chat_with_gemini(prompt):
    client = _get_client()
    # Ask for a short answer — Jarvis can't listen while it's talking,
    # so shorter replies mean less time before it hears you again.
    instructed_prompt = (
        f"Answer in at most {GEMINI_MAX_WORDS} words, conversationally, "
        f"as a voice assistant speaking out loud would.\n\nUser: {prompt}"
    )
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=instructed_prompt,
        config=types.GenerateContentConfig(
            thinking_config=types.ThinkingConfig(thinking_budget=0)
        )
    )
    return response.text
