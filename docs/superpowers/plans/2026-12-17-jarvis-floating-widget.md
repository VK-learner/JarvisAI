# JARVIS Floating Widget Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A floating JARVIS icon that opens a compact chat box, with the server and icon starting at login.

**Architecture:** One GTK 3 window (system python3) that switches between a 64 px drawn-ring icon and a 420x600 box holding a WebKit2 view of http://localhost:8000. Pure geometry/persistence logic lives in a GTK-free module so the venv pytest can test it. systemd user service runs the server; an XDG autostart entry runs the widget.

**Tech Stack:** Python 3 system interpreter, PyGObject GTK 3.0 + WebKit2 4.1, cairo, systemd --user, XDG autostart.

**Spec:** `docs/superpowers/specs/2026-12-17-jarvis-floating-widget-design.md`

## Global Constraints
- X11 only (GNOME 46, WaylandEnable=false). No new packages.
- Widget runs on `/usr/bin/python3` (gi lives there, not in `.venv`).
- Icon 64x64; box 420x600; drag threshold 4 px; position file `~/.config/jarvis/widget.json`.
- Quit closes the widget only; `jarvis.service` keeps running.

## Review Focus
1. Saved position off-screen (monitor unplugged / resolution changed) -> icon clamped back on screen.
2. Icon near the right/bottom edge -> box opens fully on screen (flips left/up).
3. Corrupt or missing `widget.json` -> default bottom-right position, no crash.
4. Server not up yet at login -> box shows "JARVIS is starting..." and retries until the page loads.
5. Widget launched twice (autostart + app menu) -> second instance exits; only one icon.

Tests for 1-3 are in Task 1; 4-5 are checked manually in Task 2.

---

### Task 1: Geometry and position store (GTK-free)

**Files:**
- Create: `desktop/widget_logic.py`
- Test: `tests/test_widget_logic.py`

**Interfaces:**
- Produces:
  - `ICON = 64`, `BOX_W = 420`, `BOX_H = 600`, `DRAG_PX = 4`, `MARGIN = 24`
  - `default_icon_pos(screen_w: int, screen_h: int) -> tuple[int, int]` (bottom-right, MARGIN from edges)
  - `clamp(x: int, y: int, w: int, h: int, screen_w: int, screen_h: int) -> tuple[int, int]`
  - `box_pos(icon_x: int, icon_y: int, screen_w: int, screen_h: int) -> tuple[int, int]` (box beside the icon: left of it if there is no room on the right, bottom aligned with icon bottom, clamped)
  - `is_drag(dx: float, dy: float) -> bool`
  - `load_pos(path: Path, screen_w: int, screen_h: int) -> tuple[int, int]` / `save_pos(path: Path, x: int, y: int) -> None`

- [ ] Step 1: tests: default is `(sw-64-24, sh-64-24)`; `clamp(5000, 5000, 64, 64, 1920, 1080) == (1856, 1016)`; `clamp(-50, -50, ...) == (0, 0)`; `box_pos` near right edge returns `x + 420 <= sw` and near top `y >= 0`; `is_drag(3,0)` False, `is_drag(3,3)` True; `load_pos` on missing file and on `"{bad json"` returns default; save then load round-trips and clamps.
- [ ] Step 2: run `.venv/bin/pytest tests/test_widget_logic.py -q` -> FAIL (module missing).
- [ ] Step 3: implement `desktop/widget_logic.py` (stdlib only; `save_pos` creates parent dir).
- [ ] Step 4: run again -> PASS.

### Task 2: The widget window

**Files:**
- Create: `desktop/jarvis_widget.py`

**Interfaces:**
- Consumes: everything from Task 1 (import via sys.path of its own folder).

- [ ] Step 1: Single instance via `Gtk.Application(application_id="local.jarvis.widget")`.
- [ ] Step 2: Icon mode: undecorated, keep-above, skip taskbar/pager, sticky, RGBA visual, cairo-drawn glowing ring (page colours `#2bb6ff`, `#8fe3ff`); press+move beyond `DRAG_PX` -> `begin_move_drag`, save position on release; plain click -> box mode.
- [ ] Step 3: Box mode: same window resized to 420x600 at `box_pos`, header with title "JARVIS" and buttons `_` (back to icon), fit (toggle maximize), `x` (quit app); WebKit2 view created once and kept across mode switches; on load failure show "JARVIS is starting..." and retry every 2 s.
- [ ] Step 4: Manual check on DISPLAY=:0: icon appears, drags, click opens box with chat, `_` returns, fit fills screen and back, `x` quits; launching twice shows one icon; with server stopped the box shows the starting message and recovers when it starts. Screenshot to confirm.

### Task 3: Start at login + install script

**Files:**
- Create: `desktop/install.sh`, `desktop/jarvis.service`, `desktop/jarvis-widget.desktop`
- Modify: `run_jarvis.sh` (if the service is active, just open the page instead of starting a second server)

- [ ] Step 1: `jarvis.service`: `ExecStart=%h/VK/JARVIS/.venv/bin/python main.py`, `WorkingDirectory=%h/VK/JARVIS`, `Restart=on-failure`, `WantedBy=default.target`; PATH includes `%h/.local/bin` so `claude` is found.
- [ ] Step 2: `jarvis-widget.desktop`: `Exec=/usr/bin/python3 %h-expanded path/desktop/jarvis_widget.py`, `Name=JARVIS`, `X-GNOME-Autostart-enabled=true`.
- [ ] Step 3: `install.sh` (re-runnable): copy service to `~/.config/systemd/user/`, `systemctl --user daemon-reload && enable --now jarvis.service`; write desktop entry to `~/.config/autostart/` and `~/.local/share/applications/`.
- [ ] Step 4: stop the hand-started server, run install, verify `systemctl --user is-active jarvis` = active, page returns 200, `systemctl --user is-enabled jarvis` = enabled.
- [ ] Step 5: update `~/jetson-notes.md`; full `pytest -q`; commit.
