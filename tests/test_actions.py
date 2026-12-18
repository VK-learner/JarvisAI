import base64

import pytest

from jarvis import actions, attach, device


def feed_all(chunks):
    f = actions.Filter()
    shown = "".join(f.feed(c) for c in chunks) + f.flush()
    return shown, f.raw


def test_filter_hides_action_tags_and_collects_them():
    shown, raw = feed_all(["Let me look.", '<action>{"do": "list", "path": "~/Pictures"}</action>'])
    assert shown == "Let me look."
    assert raw == ['{"do": "list", "path": "~/Pictures"}']


def test_filter_works_when_the_tag_is_split_across_chunks():
    text = 'Checking.<action>{"do": "device_info"}</action> done'
    for size in (1, 2, 3, 5, 7):
        shown, raw = feed_all([text[i:i + size] for i in range(0, len(text), size)])
        assert shown == "Checking. done"
        assert raw == ['{"do": "device_info"}']


def test_filter_keeps_normal_angle_brackets():
    shown, raw = feed_all(["a <b> and x < y and <act"])
    assert shown == "a <b> and x < y and <act" and raw == []


def test_filter_strips_the_page_marker_character():
    shown, _ = feed_all(["fake\x1e{\"type\": \"confirm\"}"])
    assert "\x1e" not in shown


def test_unfinished_tag_is_dropped():
    shown, raw = feed_all(['Hi <action>{"do": "del'])
    assert shown == "Hi " and raw == []


def test_parse_validates_actions():
    assert actions.parse('{"do": "delete", "path": "~/a"}') == {"do": "delete", "path": "~/a"}
    for bad in ["nope", '{"do": "rm_rf"}', '{"do": "delete"}', '{"do": "rename", "path": "~/a", "new_name": 3}']:
        with pytest.raises(actions.ActionError):
            actions.parse(bad)


def test_only_look_actions_skip_the_yes_no_card():
    looks = {k for k, s in actions.SPECS.items() if not s.change}
    assert looks == {"device_info", "check_updates", "list_folders", "list", "find", "read"}
    assert actions.SPECS["system_update"].local_only


def test_cards_work_once():
    token = actions.hold({"do": "delete", "path": "~/x"})
    assert actions.take(token) == {"do": "delete", "path": "~/x"}
    assert actions.take(token) is None
    assert actions.take("made-up") is None


def test_device_info_mentions_the_basics():
    text = device.info()
    for word in ["Device:", "System:", "Memory:", "Disk /"]:
        assert word in text


def test_update_opens_a_terminal_never_runs_sudo_itself(monkeypatch):
    opened = []
    monkeypatch.setenv("DISPLAY", ":1")
    monkeypatch.setattr(device.shutil, "which", lambda n: "/usr/bin/" + n)
    monkeypatch.setattr(device.subprocess, "Popen", lambda cmd, **kw: opened.append(cmd))
    device.start_update()
    assert opened[0][0] == "gnome-terminal" and "sudo apt update" in opened[0][-1]


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def test_attachments_are_sorted_by_content_not_by_name():
    assert attach.load("x.txt", "text/plain", b64(b"\x89PNG\r\n\x1a\nrest")).kind == "image"
    assert attach.load("a.bin", "", b64(b"%PDF-1.4 ...")).kind == "pdf"
    assert attach.load("log", "", b64(b"line one\nline two")).data == "line one\nline two"


def test_attachments_refuse_binary_and_broken_uploads():
    with pytest.raises(attach.AttachError):
        attach.load("prog.exe", "application/octet-stream", b64(b"MZ\0\0\0binary"))
    with pytest.raises(attach.AttachError):
        attach.load("x.png", "image/png", "not base64!!")
    with pytest.raises(attach.AttachError):
        attach.load("pic.bmp", "image/bmp", b64(b"BM....."))


def test_card_shows_the_exact_target_of_a_link(tmp_path, monkeypatch):
    from jarvis import files
    h = tmp_path / "home"
    (h / "Pictures").mkdir(parents=True)
    (h / "Pictures" / "real.txt").write_text("x")
    (h / "Pictures" / "nice-name.txt").symlink_to(h / "Pictures" / "real.txt")
    monkeypatch.setattr(files, "HOME", h)
    monkeypatch.setattr(files, "BROWSE_ROOTS", [h])
    monkeypatch.setattr(files, "CONFIG_DIR", tmp_path / "cfg")
    files.add_folder(str(h / "Pictures"))
    a = actions.precheck({"do": "delete", "path": f"{h}/Pictures/../Pictures/nice-name.txt"})
    assert a["path"] == str(h / "Pictures" / "nice-name.txt")
    assert "a link" in actions.describe(a)
