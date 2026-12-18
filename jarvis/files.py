"""JARVIS's file actions, only inside the folders VK has chosen (with the + > Folder picker).

Rules, checked here on every action (whatever the AI asks for):
- the path must be inside one of the chosen folders, after following links;
- hidden files and folders (names starting with ".") are never touched;
- a chosen folder itself can't be renamed, moved or deleted;
- delete moves to the Trash (undo from the Files app), and overwriting a file trashes the old copy first.
"""
import fnmatch
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

HOME = Path.home()
CONFIG_DIR = Path(os.environ.get("JARVIS_CONFIG_DIR") or HOME / ".config" / "jarvis")
BROWSE_ROOTS = [HOME, Path("/media"), Path("/mnt")]   # where the folder picker may look
MAX_LIST = 300            # entries shown from one folder
MAX_FOUND = 100           # search results
MAX_SCAN = 50_000         # entries a search may look at
MAX_READ = 100_000        # characters of a file sent to the AI
MAX_WRITE = 1_000_000     # characters JARVIS may write into a file


class FileError(Exception):
    """A file action that isn't allowed or didn't work; the message is shown to VK."""


def _config() -> Path:
    return CONFIG_DIR / "folders.json"


def nice(p: Path | str) -> str:
    """/home/vk/Pictures -> ~/Pictures"""
    p = Path(p)
    try:
        rel = p.relative_to(HOME)
        return "~" if str(rel) == "." else f"~/{rel}"
    except ValueError:
        return str(p)


def _hidden(p: Path) -> bool:
    return any(part.startswith(".") for part in p.parts)


def _in_browse_roots(p: Path) -> bool:
    return any(p == r or p.is_relative_to(r) for r in BROWSE_ROOTS)


# ---------- the chosen folders ----------
def folders() -> list[Path]:
    try:
        data = json.loads(_config().read_text())
        return [Path(p) for p in data.get("folders", []) if isinstance(p, str)]
    except (OSError, ValueError):
        return []


def _save(paths: list[Path]) -> None:
    _config().parent.mkdir(parents=True, exist_ok=True)
    tmp = _config().with_suffix(".tmp")
    tmp.write_text(json.dumps({"folders": [str(p) for p in paths]}, indent=2))
    tmp.replace(_config())


def add_folder(path: str) -> Path:
    p = Path(path).expanduser()
    try:
        p = p.resolve(strict=True)
    except OSError:
        raise FileError(f"{path} doesn't exist")
    if not p.is_dir():
        raise FileError(f"{nice(p)} is not a folder")
    if not _in_browse_roots(p) or _hidden(p.relative_to(p.anchor)):
        raise FileError(f"{nice(p)} can't be chosen: pick a folder in your home folder, /media or /mnt")
    current = folders()
    if p not in current:
        _save(current + [p])
    return p


def remove_folder(path: str) -> None:
    p = Path(path).expanduser()
    _save([f for f in folders() if f != p])


def browse(path: str | None) -> dict:
    """For the folder picker: the sub-folders of one folder."""
    p = Path(path).expanduser() if path else HOME
    try:
        p = p.resolve(strict=True)
    except OSError:
        raise FileError(f"{nice(p)} doesn't exist")
    if not p.is_dir() or not _in_browse_roots(p) or _hidden(p.relative_to(p.anchor)):
        raise FileError(f"{nice(p)} can't be opened here")
    try:
        dirs = sorted((c.name for c in p.iterdir() if c.is_dir() and not c.name.startswith(".")), key=str.lower)
    except PermissionError:
        dirs = []
    parent = p.parent if p != p.parent and _in_browse_roots(p.parent) else None
    return {"path": str(p), "nice": nice(p), "parent": str(parent) if parent else None,
            "dirs": dirs, "roots": [str(r) for r in BROWSE_ROOTS if r.is_dir()]}


# ---------- path checks ----------
def _root_of(p: Path) -> Path | None:
    for root in folders():
        if p == root or p.is_relative_to(root):
            return root
    return None


def check(path: str, *, exists: bool = True, not_root: bool = False, follow: bool = True) -> Path:
    """The real path for `path`, if JARVIS may touch it; otherwise FileError.

    follow=False: a link at the end of the path is the thing acted on (delete/rename/move the link itself,
    never the file it points to)."""
    if not isinstance(path, str) or not path.strip():
        raise FileError("No path given")
    p = Path(path.strip()).expanduser()
    if not p.is_absolute():
        raise FileError(f"{path}: use a full path, like ~/Pictures/photo.jpg")
    if exists and not follow:
        try:
            p = p.parent.resolve(strict=True) / p.name
        except OSError:
            raise FileError(f"{nice(p.parent)} doesn't exist")
        if p.name in ("", ".", "..") or not (p.exists() or p.is_symlink()):
            raise FileError(f"{nice(p)} doesn't exist")
    elif exists:
        try:
            p = p.resolve(strict=True)
        except OSError:
            raise FileError(f"{nice(p)} doesn't exist")
    else:
        try:
            p = p.parent.resolve(strict=True) / p.name
        except OSError:
            raise FileError(f"{nice(p.parent)} doesn't exist")
        if p.exists() or p.is_symlink():
            raise FileError(f"{nice(p)} already exists")
    root = _root_of(p)
    if root is None:
        allowed = ", ".join(nice(f) for f in folders()) or "none yet"
        raise FileError(f"{nice(p)} is outside your chosen folders ({allowed}). Add it with + > Folder.")
    if _hidden(p.relative_to(root)):
        raise FileError(f"{nice(p)} is hidden; JARVIS doesn't touch hidden files")
    if not_root and p == root:
        raise FileError(f"{nice(p)} is one of your chosen folders; JARVIS can't move or delete it")
    return p


def _name(new_name: str) -> str:
    if not isinstance(new_name, str) or not new_name.strip():
        raise FileError("No new name given")
    new_name = new_name.strip()
    if "/" in new_name or new_name in (".", "..") or new_name.startswith("."):
        raise FileError(f"{new_name!r} isn't a valid name (no slashes, can't start with a dot)")
    return new_name


def _size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


# ---------- read-only actions (run without asking) ----------
def list_folders() -> str:
    fs = folders()
    if not fs:
        return "No folders chosen yet. VK can add one with + > Folder."
    return "Chosen folders:\n" + "\n".join(f"- {f}" for f in fs)


def list_dir(path: str) -> str:
    p = check(path)
    if not p.is_dir():
        raise FileError(f"{nice(p)} is not a folder")
    entries = sorted((c for c in p.iterdir() if not c.name.startswith(".")),
                     key=lambda c: (not c.is_dir(), c.name.lower()))
    lines = []
    for c in entries[:MAX_LIST]:
        try:
            st = c.stat()
        except OSError:
            continue
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime))
        lines.append(f"{c.name}/  (folder, {when})" if c.is_dir() else f"{c.name}  ({_size(st.st_size)}, {when})")
    more = f"\n...and {len(entries) - MAX_LIST} more" if len(entries) > MAX_LIST else ""
    return f"{p} ({len(entries)} items):\n" + ("\n".join(lines) or "(empty)") + more


def find(folder: str, name: str) -> str:
    root = check(folder)
    if not root.is_dir():
        raise FileError(f"{nice(root)} is not a folder")
    if not isinstance(name, str) or not name.strip():
        raise FileError("No name to search for")
    pattern = name.strip().lower()
    if not any(ch in pattern for ch in "*?["):
        pattern = f"*{pattern}*"
    found, scanned = [], 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for n in dirnames + filenames:
            scanned += 1
            if not n.startswith(".") and fnmatch.fnmatch(n.lower(), pattern):
                found.append(os.path.join(dirpath, n) + ("/" if n in dirnames else ""))
                if len(found) >= MAX_FOUND:
                    break
        if len(found) >= MAX_FOUND or scanned >= MAX_SCAN:
            break
    if not found:
        return f"Nothing matching {name!r} in {root}"
    note = " (stopped early: showing the first matches)" if len(found) >= MAX_FOUND or scanned >= MAX_SCAN else ""
    return f"Matches for {name!r} in {root}{note}:\n" + "\n".join(found)


def read(path: str) -> str:
    p = check(path)
    if p.is_dir():
        raise FileError(f"{nice(p)} is a folder; list it instead")
    with open(p, "rb") as f:
        data = f.read(MAX_READ * 4 + 1)
    if b"\0" in data[:8192]:
        raise FileError(f"{nice(p)} isn't a text file. To show JARVIS a picture or PDF, attach it with +.")
    text = data.decode("utf-8", errors="replace")
    cut = len(text) > MAX_READ or len(data) > MAX_READ * 4
    return f"Contents of {p}:\n{text[:MAX_READ]}" + ("\n[...file cut off here]" if cut else "")


# ---------- changes (only after VK presses Yes) ----------
def trash(path: str) -> str:
    p = check(path, not_root=True, follow=False)
    r = subprocess.run(["gio", "trash", "--", str(p)], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise FileError(f"Couldn't move {nice(p)} to the Trash: {r.stderr.strip() or 'gio failed'}")
    return f"Moved {nice(p)} to the Trash"


def rename(path: str, new_name: str) -> str:
    p = check(path, not_root=True, follow=False)
    target = check(str(p.parent / _name(new_name)), exists=False)
    p.rename(target)
    return f"Renamed {nice(p)} to {target.name}"


def _into(path: str, to: str, follow: bool = True) -> tuple[Path, Path]:
    p = check(path, not_root=True, follow=follow)
    dest = check(to)
    if not dest.is_dir():
        raise FileError(f"{nice(dest)} is not a folder")
    if not p.is_symlink() and (dest == p or dest.is_relative_to(p)):
        raise FileError(f"Can't put {nice(p)} inside itself")
    return p, check(str(dest / p.name), exists=False)


def move(path: str, to: str) -> str:
    p, target = _into(path, to, follow=False)
    shutil.move(str(p), str(target))
    return f"Moved {nice(p)} to {nice(target.parent)}"


def copy(path: str, to: str) -> str:
    p, target = _into(path, to)
    if p.is_dir():
        shutil.copytree(p, target, symlinks=True)
    else:
        shutil.copy2(p, target)
    return f"Copied {nice(p)} to {nice(target.parent)}"


def make_folder(path: str) -> str:
    p = check(path, exists=False)
    _name(p.name)
    p.mkdir()
    return f"Created folder {nice(p)}"


def write(path: str, content: str) -> str:
    if not isinstance(content, str):
        raise FileError("No content to write")
    if len(content) > MAX_WRITE:
        raise FileError("That's too much text for one file")
    p = Path(path.strip()).expanduser() if isinstance(path, str) else None
    if p is not None and (p.exists() or p.is_symlink()):
        p = check(path, not_root=True)          # writes through a link only if its target is allowed too
        if p.is_dir():
            raise FileError(f"{nice(p)} is a folder")
        trash(str(p))                      # keep the old version in the Trash
        p.write_text(content)
        return f"Updated {nice(p)} (old version is in the Trash)"
    p = check(path, exists=False)
    _name(p.name)
    p.write_text(content)
    return f"Created {nice(p)}"
