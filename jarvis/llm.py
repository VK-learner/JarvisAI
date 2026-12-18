"""Asks Claude or Gemini, through their CLIs you are logged into, and streams JARVIS's reply.

No API keys: each CLI uses its own saved login (Claude Code: your Claude plan; Antigravity CLI `agy`:
your Google AI Pro plan). The AIs themselves get no tools: Claude gets no tools or MCP servers;
Antigravity gets deny rules for every tool (files, URLs, commands, MCP) and runs headless and sandboxed;
only its Google web search stays. Prompts go on stdin, never on the command line.

To look at or change VK's files and device, the AI writes JARVIS action tags in its reply; JARVIS's own
server checks and runs them (see actions.py), asking VK first for every change.
"""
import asyncio
import json
import os
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import AsyncIterator

from . import actions
from .attach import as_text, block

LOCAL_BIN = Path.home() / ".local/bin"
CLAUDE_BIN = os.environ.get("JARVIS_CLAUDE") or shutil.which("claude") or str(LOCAL_BIN / "claude")
AGY_BIN = os.environ.get("JARVIS_AGY") or shutil.which("agy") or str(LOCAL_BIN / "agy")
STATE_DIR = Path.home() / ".cache" / "jarvis"   # Antigravity's work folder (holds only JARVIS's instructions)
# Deny rules win over every other permission setting; "*" covers the whole action namespace.
AGY_SETTINGS = json.dumps({"permissions": {"deny": [
    "read_file(*)", "write_file(*)", "read_url(*)", "execute_url(*)", "download_url(*)", "command(*)", "mcp(*)",
]}})
AGY_RULES = (
    "[JARVIS chat: answer in text only. Do not run commands, edit files or use the browser yourself; you may "
    "search the web for recent facts. To look at or change VK's files or device, write JARVIS action tags as "
    "the instructions describe. Do not mention plans or tasks.]"
)

SYSTEM_PROMPT = (
    "You are JARVIS, a calm, witty British technical assistant. The user is VK. Only when VK greets you "
    "(hi, hello, hey), reply with \"Hey VK\" and nothing about yourself; otherwise never start with a greeting, "
    "and never introduce yourself or say your name. You help with programming and debugging, "
    "computer networking, cybersecurity and ethical hacking, and Linux (especially Ubuntu). "
    "The user works on an NVIDIA Jetson Orin Nano running Ubuntu 24.04 (arm64, JetPack 7): prefer commands and "
    "packages that work there, and say when something is x86-only. "
    "The user is learning ethical hacking for authorised testing, CTFs and their own lab machines. "
    "Lead with the answer in a short first sentence (replies may be read aloud), then explain briefly. Use Markdown: fenced code blocks with a language tag for every "
    "command or piece of code, numbered steps for procedures, short paragraphs; avoid tables. "
    "Explain what each important command does, and warn when a command is destructive or needs sudo. "
    "Keep simple questions short; give full detail when the question needs it. No emojis. "
    "You cannot run shell commands or browse yourself. "
    "If you are unsure about something recent (versions, CVEs, releases), say so.\n\n" + actions.PROMPT
)
MAX_HISTORY = 20          # messages of past conversation sent with each question
MEDIA_MESSAGES = 3        # pictures/PDFs are sent again only from the last 3 messages that had them
REPLY_TIMEOUT = 300       # seconds with no output before giving up


@dataclass(frozen=True)
class Model:
    id: str
    label: str
    provider: str          # "claude" or "agy" (Gemini through the Antigravity CLI)
    name: str | None       # model name passed to the CLI; None = the CLI's own default


MODELS = {m.id: m for m in [
    Model("auto", "Auto (best for each question)", "auto", ""),
    Model("claude-haiku", "Claude Haiku 5.5", "claude", "claude-haiku-5-5"),
    Model("claude-sonnet", "Claude Sonnet 5.5", "claude", "claude-sonnet-5-5"),
    Model("claude-opus", "Claude Opus 5.5", "claude", "claude-opus-5-5"),
    Model("gemini-fast", "Gemini 4 (fast)", "agy", "gemini-4-hydrogen-low"),
    Model("gemini", "Gemini 4", "agy", "gemini-4-hydrogen-medium"),
    Model("gemini-deep", "Gemini 4 (deep)", "agy", "gemini-4-hydrogen-high"),
]}
DEFAULT_MODEL = os.environ.get("JARVIS_MODEL", "auto")
BIN = {"claude": lambda: CLAUDE_BIN, "agy": lambda: AGY_BIN}
NAME = {"claude": "Claude", "agy": "Gemini"}


class BrainOffline(Exception):
    """The AI's CLI is missing or could not start."""


class BrainError(Exception):
    """The AI answered with an error (not logged in, usage limit, crash...)."""


def get_model(model_id: str | None) -> Model:
    model = MODELS.get(model_id or DEFAULT_MODEL)
    if not model:
        raise ValueError(f"unknown model {model_id!r}")
    return model


def is_available(model: Model) -> bool:
    if model.provider == "auto":
        return is_available(MODELS["claude-sonnet"])
    return os.access(BIN[model.provider](), os.X_OK)


# ---------- Auto: pick a model for each question (instant: words and length only, no extra AI call) ----------
_RECENT = re.compile(r"\b(latest|newest|news|today|this (week|month|year)|current(ly)? (version|release)|"
                     r"just released|recent(ly)?|cve-\d{4}|20(2[6-9]|3\d)|right now)\b", re.I)
_HARD = re.compile(r"\b(design|architect(ure)?|in depth|in-depth|deep dive|in detail|thoroughly|"
                   r"compare|trade-?offs?|refactor|optimi[sz]e|review (my|this)|audit|threat model|"
                   r"plan (a|my|the)|from scratch)\b", re.I)
_TECH = re.compile(r"(```|\berror\b|\bfix\b|\bdebug|\bconfig|\bscript\b|\bcode\b|traceback|exception|"
                   r"\bwhy (does|is|do)\b|\bhow (do|can|should) i (set up|setup|configure|install|build|write|make))", re.I)


def pick_model(messages: list[dict], spoken: bool = False) -> str:
    """Model for this question: recent info -> Gemini (web search), hard/long -> Opus,
    short or spoken -> Haiku (fastest), everything else -> Sonnet."""
    q = messages[-1]["content"] if messages else ""
    words = len(q.split())
    if _RECENT.search(q):            # Gemini can search the web; without it, Sonnet knows the most
        return "gemini" if is_available(MODELS["gemini"]) else "claude-sonnet"
    if _HARD.search(q) or len(q) > 1500:
        return "claude-opus"
    if spoken or (words <= 12 and "```" not in q):
        return "claude-haiku"
    if _TECH.search(q) or words > 12:
        return "claude-sonnet"
    return "claude-haiku"


def claude_command(name: str) -> list[str]:
    return [
        CLAUDE_BIN, "-p",
        "--model", name,
        "--system-prompt", SYSTEM_PROMPT,
        "--tools", "",                 # no tools: chat only
        "--strict-mcp-config",         # no MCP servers
        "--setting-sources", "",       # ignore your Claude Code settings/permissions
        "--disable-slash-commands",
        "--no-session-persistence",    # don't fill your Claude history with JARVIS chats
        "--input-format", "stream-json",   # one JSON message on stdin: text plus any pictures/PDFs
        "--output-format", "stream-json", "--include-partial-messages", "--verbose",
    ]


def agy_command(name: str) -> list[str]:
    return [
        AGY_BIN,
        "--input-format", "stream-json",   # the prompt comes on stdin (not visible to other users in `ps`)
        "--output-format", "stream-json",
        "--sandbox",                       # terminal restrictions
        "--settings", AGY_SETTINGS,        # deny every tool for this session (never saved)
        "--model", name,                   # and never --dangerously-skip-permissions
    ]


def agy_stdin(messages: list[dict]) -> str:
    """One stream-json "user" event: JARVIS rules + recent transcript."""
    content = f"{AGY_RULES}\n\n{actions.PROMPT}\n\n{build_prompt(messages)}"
    return json.dumps({"event": "user", "message": {"content": content}}) + "\n"


def agy_workspace() -> Path:
    """Antigravity's work folder: empty except JARVIS's instructions, which it reads as project context."""
    ws = STATE_DIR / "agy-workspace"
    ws.mkdir(parents=True, exist_ok=True)
    rules = ws / ".antigravity.md"
    text = f"# JARVIS\n\n{SYSTEM_PROMPT}\n\n{AGY_RULES}\n"
    if not rules.exists() or rules.read_text() != text:
        rules.write_text(text)
    return ws


def build_prompt(messages: list[dict]) -> str:
    """The CLIs take one prompt, so send recent history as a labelled transcript.

    Labelling every line also means a message like "/usage" is never read as a CLI command.
    """
    recent = messages[-MAX_HISTORY:]
    *past, latest = recent
    parts = []
    if past:
        parts.append("Conversation so far:")
        parts += [_line(m) for m in past]
        parts.append("")
    parts.append(_line(latest))
    return "\n".join(parts)


def _line(m: dict) -> str:
    who = "User" if m["role"] == "user" else "JARVIS"
    extra = "".join("\n" + as_text(i) for i in m.get("items") or [])
    return f"{who}: {m['content']}{extra}"


def has_media(messages: list[dict]) -> bool:
    return any(i.media for m in messages[-MAX_HISTORY:] for i in m.get("items") or [])


def claude_stdin(messages: list[dict]) -> str:
    """One stream-json user message: recent pictures/PDFs (each labelled), then the transcript."""
    content = []
    with_media = [m for m in messages[-MAX_HISTORY:] if any(i.media for i in m.get("items") or [])]
    for m in with_media[-MEDIA_MESSAGES:]:
        for i in m["items"]:
            if i.media:
                content += [{"type": "text", "text": f"[{i.name}]"}, block(i)]
    content.append({"type": "text", "text": build_prompt(messages)})
    return json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n"


def _parse_claude(msg: dict) -> tuple[str | None, str | None]:
    """-> (reply text, error) from one Claude stream-json line."""
    if msg.get("type") == "stream_event":
        ev = msg.get("event", {})
        if ev.get("type") == "content_block_delta" and ev.get("delta", {}).get("type") == "text_delta":
            return ev["delta"].get("text") or None, None
    elif msg.get("type") == "result" and msg.get("is_error"):
        return None, str(msg.get("result") or msg.get("subtype") or "unknown error")
    return None, None


def _parse_agy(msg: dict) -> tuple[str | None, str | None]:
    """-> (reply text, error) from one Antigravity stream-json line."""
    if msg.get("event") == "step_update":
        step = msg.get("step_update") or {}
        if step.get("step_type") == "agent_response":
            return step.get("text_delta") or None, None
    elif msg.get("event") == "result":
        res = msg.get("result") or {}
        if res.get("status") == "ERROR":
            return None, str(res.get("error") or "unknown error")
        if res.get("denied_actions"):
            return None, DENIED
    return None, None


DENIED = "Gemini tried to run a command or change a file, which JARVIS blocks. Ask how to do it instead."


async def stream_chat(messages: list[dict], model_id: str | None = None, cmd: list[str] | None = None) -> AsyncIterator[str]:
    model = get_model(model_id)
    if model.provider == "auto":
        model = get_model(pick_model(messages))
    who = NAME[model.provider]
    if model.provider == "claude":
        cmd, cwd, parse, stdin_text = cmd or claude_command(model.name), tempfile.gettempdir(), _parse_claude, claude_stdin(messages)
    else:
        cmd, cwd, parse, stdin_text = cmd or agy_command(model.name), agy_workspace(), _parse_agy, agy_stdin(messages)

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            cwd=cwd,
            limit=16 * 1024 * 1024,     # stream-json lines can be long
        )
    except OSError as e:
        raise BrainOffline(f"{cmd[0]}: {e.strerror or e}") from e

    stderr_task = asyncio.create_task(proc.stderr.read())  # read alongside stdout so neither pipe fills up
    try:
        proc.stdin.write(stdin_text.encode())
        await proc.stdin.drain()
        proc.stdin.close()

        error = None
        got_text = False
        while True:
            try:
                line = await asyncio.wait_for(proc.stdout.readline(), REPLY_TIMEOUT)
            except asyncio.TimeoutError:
                raise BrainError(f"no answer from {who} after {REPLY_TIMEOUT} s")
            if not line:
                break
            try:
                msg = json.loads(line)
            except ValueError:
                continue  # CLIs sometimes print plain status lines
            if not isinstance(msg, dict):
                continue
            text, err = parse(msg)
            if text:
                got_text = True
                yield text
            if err and not (err == DENIED and got_text):  # a blocked tool only matters if there was no answer
                error = err

        code = await proc.wait()
        if error:
            raise BrainError(error[:300])
        if code != 0:
            stderr = (await stderr_task).decode(errors="replace").strip()
            raise BrainError((stderr or f"{who} exited with code {code}")[-300:])
    finally:
        if proc.returncode is None:  # reply stopped early (Stop button, page closed): end the CLI too
            proc.kill()
            await proc.wait()
        stderr_task.cancel()
