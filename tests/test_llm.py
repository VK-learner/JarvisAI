import json
import sys

import pytest

from jarvis import llm


async def collect(it):
    return [t async for t in it]


def fake_claude(*lines, exit_code=0, stderr=""):
    """A command that acts like `claude -p --output-format stream-json`: prints the given JSON lines."""
    out = "\n".join(json.dumps(l) for l in lines)
    script = f"import sys; sys.stdin.read(); print({out!r}); sys.stderr.write({stderr!r}); sys.exit({exit_code})"
    return [sys.executable, "-c", script]


def delta(text):
    return {"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": text}}}


OK_RESULT = {"type": "result", "subtype": "success", "is_error": False, "result": "Hello, sir."}


async def test_streams_text_deltas_in_order():
    cmd = fake_claude({"type": "system", "subtype": "init"}, delta("Hello"), delta(", sir."), {"type": "assistant"}, OK_RESULT)
    tokens = await collect(llm.stream_chat([{"role": "user", "content": "hi"}], cmd=cmd))
    assert tokens == ["Hello", ", sir."]


async def test_error_result_raises_brain_error_with_reason():
    cmd = fake_claude({"type": "result", "subtype": "success", "is_error": True, "result": "Not logged in · Please run /login"})
    with pytest.raises(llm.BrainError, match="Not logged in"):
        await collect(llm.stream_chat([{"role": "user", "content": "hi"}], cmd=cmd))


async def test_crash_raises_brain_error_with_stderr():
    cmd = fake_claude(exit_code=1, stderr="boom: something broke")
    with pytest.raises(llm.BrainError, match="boom"):
        await collect(llm.stream_chat([{"role": "user", "content": "hi"}], cmd=cmd))


async def test_missing_cli_raises_brain_offline():
    with pytest.raises(llm.BrainOffline):
        await collect(llm.stream_chat([{"role": "user", "content": "hi"}], cmd=["/nonexistent/claude"]))


async def test_prompt_is_sent_on_stdin():
    script = "import sys, json; t = sys.stdin.read(); print(json.dumps({'type': 'stream_event', 'event': {'type': 'content_block_delta', 'delta': {'type': 'text_delta', 'text': t}}}))"
    tokens = await collect(llm.stream_chat([{"role": "user", "content": "ping"}], cmd=[sys.executable, "-c", script]))
    assert "".join(tokens) == llm.build_prompt([{"role": "user", "content": "ping"}])


def test_prompt_never_starts_with_slash_so_it_cannot_run_cli_commands():
    p = llm.build_prompt([{"role": "user", "content": "/usage"}])
    assert not p.lstrip().startswith("/")
    assert "/usage" in p


def test_prompt_includes_history_in_order_and_ends_with_latest():
    p = llm.build_prompt([
        {"role": "user", "content": "My name is Ani."},
        {"role": "assistant", "content": "Noted, Ani."},
        {"role": "user", "content": "What's my name?"},
    ])
    assert p.index("My name is Ani.") < p.index("Noted, Ani.") < p.index("What's my name?")
    assert p.rstrip().endswith("What's my name?")


def test_prompt_keeps_only_recent_history():
    msgs = [{"role": "user", "content": f"msg{i}"} for i in range(100)]
    p = llm.build_prompt(msgs)
    assert "msg99" in p and "msg0\n" not in p and "msg50" not in p


def test_default_command_has_no_tools_and_no_mcp():
    cmd = llm.claude_command()
    assert cmd[cmd.index("--tools") + 1] == ""
    assert "--strict-mcp-config" in cmd
    assert "--no-session-persistence" in cmd
    assert "JARVIS" in cmd[cmd.index("--system-prompt") + 1]
    assert cmd[cmd.index("--model") + 1] == "claude-sonnet-5-5"


def test_system_prompt_covers_the_technical_topics():
    p = llm.SYSTEM_PROMPT.lower()
    for topic in ["programming", "networking", "cybersecurity", "ethical hacking", "linux", "ubuntu", "markdown"]:
        assert topic in p
