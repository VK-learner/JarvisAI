"""Asks Claude, through the Claude Code CLI you are logged into, and streams JARVIS's reply.

Uses your normal Claude login (no API key). Claude gets no tools and no MCP servers here:
JARVIS is a plain chatbot and cannot run commands or touch files.
"""
import asyncio
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import AsyncIterator

CLAUDE_BIN = os.environ.get("JARVIS_CLAUDE") or shutil.which("claude") or str(Path.home() / ".local/bin/claude")
MODEL = os.environ.get("JARVIS_MODEL", "claude-sonnet-5-5")
SYSTEM_PROMPT = (
    "You are JARVIS, a calm, witty British technical assistant. You help with programming and debugging, "
    "computer networking, cybersecurity and ethical hacking, and Linux (especially Ubuntu). "
    "The user works on an NVIDIA Jetson Orin Nano running Ubuntu 24.04 (arm64, JetPack 7): prefer commands and "
    "packages that work there, and say when something is x86-only. "
    "The user is learning ethical hacking for authorised testing, CTFs and their own lab machines. "
    "Lead with the answer, then explain briefly. Use Markdown: fenced code blocks with a language tag for every "
    "command or piece of code, numbered steps for procedures, short paragraphs; avoid tables. "
    "Explain what each important command does, and warn when a command is destructive or needs sudo. "
    "Keep simple questions short; give full detail when the question needs it. No emojis. "
    "You are a chat assistant only: you cannot run commands, browse, or change files. "
    "If you are unsure about something recent (versions, CVEs, releases), say so."
)
MAX_HISTORY = 20          # messages of past conversation sent with each question
REPLY_TIMEOUT = 300       # seconds with no output before giving up


class BrainOffline(Exception):
    """The Claude CLI is missing or could not start."""


class BrainError(Exception):
    """Claude answered with an error (not logged in, usage limit, crash...)."""


def claude_command() -> list[str]:
    return [
        CLAUDE_BIN, "-p",
        "--model", MODEL,
        "--system-prompt", SYSTEM_PROMPT,
        "--tools", "",                 # no tools: chat only
        "--strict-mcp-config",         # no MCP servers
        "--setting-sources", "",       # ignore your Claude Code settings/permissions
        "--disable-slash-commands",
        "--no-session-persistence",    # don't fill your Claude history with JARVIS chats
        "--output-format", "stream-json", "--include-partial-messages", "--verbose",
    ]


def build_prompt(messages: list[dict]) -> str:
    """The CLI takes one prompt, so send recent history as a labelled transcript.

    Labelling every line also means a message like "/usage" is never read as a CLI command.
    """
    recent = messages[-MAX_HISTORY:]
    *past, latest = recent
    parts = []
    if past:
        parts.append("Conversation so far:")
        parts += [f"{'User' if m['role'] == 'user' else 'JARVIS'}: {m['content']}" for m in past]
        parts.append("")
    parts.append(f"User: {latest['content']}")
    return "\n".join(parts)


async def stream_chat(messages: list[dict], cmd: list[str] | None = None) -> AsyncIterator[str]:
    try:
        proc = await asyncio.create_subprocess_exec(
            *(cmd or claude_command()),
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            cwd=tempfile.gettempdir(),  # away from any project's CLAUDE.md
            limit=16 * 1024 * 1024,     # stream-json lines can be long
        )
    except OSError as e:
        raise BrainOffline(f"{CLAUDE_BIN}: {e.strerror or e}") from e

    stderr_task = asyncio.create_task(proc.stderr.read())  # read alongside stdout so neither pipe fills up
    try:
        proc.stdin.write(build_prompt(messages).encode())
        await proc.stdin.drain()
        proc.stdin.close()

        error = None
        while True:
            try:
                line = await asyncio.wait_for(proc.stdout.readline(), REPLY_TIMEOUT)
            except asyncio.TimeoutError:
                raise BrainError(f"no answer from Claude after {REPLY_TIMEOUT} s")
            if not line:
                break
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if msg.get("type") == "stream_event":
                ev = msg.get("event", {})
                if ev.get("type") == "content_block_delta" and ev.get("delta", {}).get("type") == "text_delta":
                    if ev["delta"].get("text"):
                        yield ev["delta"]["text"]
            elif msg.get("type") == "result" and msg.get("is_error"):
                error = str(msg.get("result") or msg.get("subtype") or "unknown error")

        code = await proc.wait()
        if error:
            raise BrainError(error[:300])
        if code != 0:
            stderr = (await stderr_task).decode(errors="replace").strip()
            raise BrainError((stderr or f"claude exited with code {code}")[:300])
    finally:
        if proc.returncode is None:  # reply stopped early (Stop button, page closed): end the CLI too
            proc.kill()
            await proc.wait()
        stderr_task.cancel()
