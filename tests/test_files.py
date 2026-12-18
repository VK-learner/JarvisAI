import pytest

from jarvis import files


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A fake home with one chosen folder (Pictures) and one not chosen (Secret)."""
    h = tmp_path / "home"
    (h / "Pictures" / "trip").mkdir(parents=True)
    (h / "Pictures" / "cat.jpg").write_bytes(b"\xff\xd8\xff cat")
    (h / "Pictures" / "notes.txt").write_text("hello")
    (h / "Pictures" / ".hidden").mkdir()
    (h / "Pictures" / ".hidden" / "key").write_text("secret")
    (h / "Secret").mkdir()
    (h / "Secret" / "pw.txt").write_text("hunter2")
    monkeypatch.setattr(files, "HOME", h)
    monkeypatch.setattr(files, "BROWSE_ROOTS", [h])
    monkeypatch.setattr(files, "CONFIG_DIR", tmp_path / "config")
    files.add_folder(str(h / "Pictures"))
    return h


def test_chosen_folders_are_saved(home):
    assert files.folders() == [home / "Pictures"]


def test_cannot_choose_hidden_or_outside_folders(home, tmp_path):
    (home / ".ssh").mkdir()
    with pytest.raises(files.FileError):
        files.add_folder(str(home / ".ssh"))
    with pytest.raises(files.FileError):
        files.add_folder(str(tmp_path))          # outside home
    with pytest.raises(files.FileError):
        files.add_folder("/etc")


def test_reading_outside_chosen_folders_is_refused(home):
    with pytest.raises(files.FileError, match="outside your chosen folders"):
        files.read(str(home / "Secret" / "pw.txt"))


def test_dotdot_and_symlinks_cannot_escape(home):
    with pytest.raises(files.FileError):
        files.read(str(home / "Pictures" / ".." / "Secret" / "pw.txt"))
    (home / "Pictures" / "link").symlink_to(home / "Secret")
    with pytest.raises(files.FileError):
        files.read(str(home / "Pictures" / "link" / "pw.txt"))


def test_hidden_files_are_never_touched(home):
    with pytest.raises(files.FileError, match="hidden"):
        files.read(str(home / "Pictures" / ".hidden" / "key"))
    assert ".hidden" not in files.list_dir(str(home / "Pictures"))


def test_list_and_find_and_read(home):
    listing = files.list_dir(str(home / "Pictures"))
    assert "trip/" in listing and "cat.jpg" in listing
    assert "cat.jpg" in files.find(str(home / "Pictures"), "CAT")
    assert "hello" in files.read(str(home / "Pictures" / "notes.txt"))


def test_relative_paths_are_refused(home):
    with pytest.raises(files.FileError, match="full path"):
        files.read("notes.txt")


def test_rename_move_copy_make_folder(home):
    pics = home / "Pictures"
    files.rename(str(pics / "notes.txt"), "todo.txt")
    assert (pics / "todo.txt").exists()
    files.make_folder(str(pics / "old"))
    files.copy(str(pics / "todo.txt"), str(pics / "old"))
    files.move(str(pics / "cat.jpg"), str(pics / "trip"))
    assert (pics / "old" / "todo.txt").exists() and (pics / "trip" / "cat.jpg").exists()


def test_rename_refuses_bad_names_and_overwrites(home):
    pics = home / "Pictures"
    for bad in ["a/b", "..", ".bashrc", ""]:
        with pytest.raises(files.FileError):
            files.rename(str(pics / "notes.txt"), bad)
    with pytest.raises(files.FileError, match="already exists"):
        files.rename(str(pics / "notes.txt"), "cat.jpg")


def test_chosen_folder_itself_cannot_be_deleted_or_moved(home):
    with pytest.raises(files.FileError, match="chosen folders"):
        files.trash(str(home / "Pictures"))
    with pytest.raises(files.FileError):
        files.move(str(home / "Pictures" / "trip"), str(home / "Pictures" / "trip"))


def test_delete_goes_to_trash_with_gio(home, monkeypatch):
    calls = []

    class Done:
        returncode, stderr = 0, ""

    monkeypatch.setattr(files.subprocess, "run", lambda cmd, **kw: calls.append(cmd) or Done())
    files.trash(str(home / "Pictures" / "cat.jpg"))
    assert calls == [["gio", "trash", "--", str(home / "Pictures" / "cat.jpg")]]


def test_write_new_file_and_overwrite_keeps_old_in_trash(home, monkeypatch):
    trashed = []
    monkeypatch.setattr(files, "trash", lambda p: trashed.append(p) or (files.Path(p).unlink()))
    files.write(str(home / "Pictures" / "new.txt"), "one")
    assert (home / "Pictures" / "new.txt").read_text() == "one"
    files.write(str(home / "Pictures" / "new.txt"), "two")
    assert (home / "Pictures" / "new.txt").read_text() == "two"
    assert trashed == [str(home / "Pictures" / "new.txt")]


def test_browse_shows_subfolders_but_not_hidden(home):
    b = files.browse(str(home))
    assert "Pictures" in b["dirs"] and "Secret" in b["dirs"]
    assert not any(d.startswith(".") for d in files.browse(str(home / "Pictures"))["dirs"])


def test_delete_and_rename_act_on_a_link_never_its_target(home, monkeypatch):
    target = home / "Pictures" / "cat.jpg"
    link = home / "Pictures" / "shortcut.jpg"
    link.symlink_to(target)
    calls = []

    class Done:
        returncode, stderr = 0, ""

    monkeypatch.setattr(files.subprocess, "run", lambda cmd, **kw: calls.append(cmd) or Done())
    files.trash(str(link))
    assert calls[0][-1] == str(link)                 # the link, not cat.jpg
    files.rename(str(link), "other.jpg")
    assert (home / "Pictures" / "other.jpg").is_symlink() and target.exists()


def test_link_pointing_outside_can_be_removed_but_not_read(home, monkeypatch):
    link = home / "Pictures" / "out"
    link.symlink_to(home / "Secret" / "pw.txt")
    with pytest.raises(files.FileError):
        files.read(str(link))
    assert files.check(str(link), not_root=True, follow=False) == link
