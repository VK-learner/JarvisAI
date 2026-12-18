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
    sent = json.loads("".join(tokens))
    assert sent["type"] == "user"
    assert sent["message"]["content"][-1] == {"type": "text", "text": llm.build_prompt([{"role": "user", "content": "ping"}])}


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
    cmd = llm.claude_command("claude-sonnet-5-5")
    assert cmd[cmd.index("--tools") + 1] == ""
    assert "--strict-mcp-config" in cmd
    assert "--no-session-persistence" in cmd
    assert "JARVIS" in cmd[cmd.index("--system-prompt") + 1]
    assert cmd[cmd.index("--model") + 1] == "claude-sonnet-5-5"


def test_model_list_has_claude_and_gemini_and_a_valid_default():
    providers = {m.provider for m in llm.MODELS.values()}
    assert providers == {"auto", "claude", "agy"}
    assert llm.DEFAULT_MODEL in llm.MODELS


def test_agy_command_never_auto_approves_and_denies_every_tool():
    cmd = llm.agy_command("gemini-4-hydrogen-medium")
    assert "--dangerously-skip-permissions" not in cmd
    assert "--sandbox" in cmd
    assert cmd[cmd.index("--output-format") + 1] == "stream-json"
    assert cmd[cmd.index("--input-format") + 1] == "stream-json"   # prompt goes on stdin, never in argv
    assert cmd[cmd.index("--model") + 1] == "gemini-4-hydrogen-medium"
    assert not any(a.startswith("--print") or a == "-p" for a in cmd)
    deny = json.loads(cmd[cmd.index("--settings") + 1])["permissions"]["deny"]
    for rule in ["read_file(*)", "write_file(*)", "read_url(*)", "execute_url(*)", "download_url(*)", "command(*)", "mcp(*)"]:
        assert rule in deny


def test_agy_stdin_is_one_user_event_with_rules_and_transcript():
    line = llm.agy_stdin([{"role": "user", "content": "hi"}])
    assert line.endswith("\n") and line.count("\n") == 1
    msg = json.loads(line)
    assert msg["event"] == "user"
    content = msg["message"]["content"]
    assert "text only" in content and content.rstrip().endswith("User: hi")


def test_agy_workspace_holds_jarvis_instructions(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "STATE_DIR", tmp_path)
    ws = llm.agy_workspace()
    assert "JARVIS" in (ws / ".antigravity.md").read_text()


def step(text):
    return {"event": "step_update", "step_update": {"step_type": "agent_response", "state": "ACTIVE", "text_delta": text}}


def agy_result(**kw):
    return {"event": "result", "result": {"status": "SUCCESS", **kw}}


async def test_agy_stream_yields_text_deltas_only():
    cmd = fake_claude(
        {"event": "init", "init": {"model": "gemini-4-hydrogen-medium"}},
        {"event": "step_update", "step_update": {"step_type": "user_input", "state": "DONE"}},
        step("Hello"), step(", sir."),
        {"event": "step_update", "step_update": {"step_type": "tool", "state": "DONE", "tool_name": "search_web"}},
        agy_result(),
    )
    tokens = await collect(llm.stream_chat([{"role": "user", "content": "hi"}], model_id="gemini", cmd=cmd))
    assert tokens == ["Hello", ", sir."]


async def test_agy_error_result_raises_brain_error():
    cmd = fake_claude({"event": "result", "result": {"status": "ERROR", "error": "Quota exceeded"}}, exit_code=1)
    with pytest.raises(llm.BrainError, match="Quota exceeded"):
        await collect(llm.stream_chat([{"role": "user", "content": "hi"}], model_id="gemini", cmd=cmd))


async def test_agy_blocked_tool_with_no_answer_explains_why():
    cmd = fake_claude(agy_result(denied_actions=[{"action": "command", "display_name": "Bash"}]))
    with pytest.raises(llm.BrainError, match="blocks"):
        await collect(llm.stream_chat([{"role": "user", "content": "run ls"}], model_id="gemini", cmd=cmd))


def test_unknown_model_id_raises():
    with pytest.raises(ValueError):
        llm.get_model("gpt-9")


def test_system_prompt_covers_the_technical_topics():
    p = llm.SYSTEM_PROMPT.lower()
    for topic in ["programming", "networking", "cybersecurity", "ethical hacking", "linux", "ubuntu", "markdown"]:
        assert topic in p


def test_system_prompt_greets_vk_without_self_introduction():
    assert "Hey VK" in llm.SYSTEM_PROMPT
    assert "never introduce yourself" in llm.SYSTEM_PROMPT
    assert "never start with a greeting" in llm.SYSTEM_PROMPT


def _ask(text):
    return [{"role": "user", "content": text}]


def test_auto_simple_question_uses_haiku():
    assert llm.pick_model(_ask("What does chmod 755 do?")) == "claude-haiku"
    assert llm.pick_model(_ask("hi")) == "claude-haiku"


def test_auto_normal_technical_question_uses_sonnet():
    q = "My Python Flask app returns a 502 behind nginx on the Jetson, how do I find out why and fix the config?"
    assert llm.pick_model(_ask(q)) == "claude-sonnet"


def test_auto_hard_or_long_question_uses_opus():
    assert llm.pick_model(_ask("Design a secure home lab network with VLANs, explained in depth")) == "claude-opus"
    assert llm.pick_model(_ask("Why does this crash?\n```python\n" + "x = 1\n" * 300 + "```")) == "claude-opus"


def test_auto_recent_info_uses_gemini_when_installed(monkeypatch):
    monkeypatch.setattr(llm, "is_available", lambda m: True)
    assert llm.pick_model(_ask("What is the latest Linux kernel version?")) == "gemini"
    assert llm.pick_model(_ask("Any news about CVE-2026-1234?")) == "gemini"


def test_auto_recent_info_falls_back_to_sonnet_without_gemini(monkeypatch):
    monkeypatch.setattr(llm, "is_available", lambda m: m.provider == "claude")
    assert llm.pick_model(_ask("What is the latest Linux kernel version?")) == "claude-sonnet"


def test_auto_spoken_questions_prefer_speed():
    q = "How do I set up an SSH key so I can log in to the Jetson from my laptop without a password?"
    assert llm.pick_model(_ask(q)) == "claude-sonnet"
    assert llm.pick_model(_ask(q), spoken=True) == "claude-haiku"


def test_auto_is_the_default_and_haiku_is_listed():
    assert llm.DEFAULT_MODEL == "auto"
    assert llm.MODELS["claude-haiku"].name == "claude-haiku-5-5"
    assert llm.MODELS["auto"].provider == "auto"
