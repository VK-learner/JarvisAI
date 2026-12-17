# JARVIS floating widget + start at login (design)

Approved by the user 2026-12-17.

## Why
The user wants JARVIS always at hand on the Jetson desktop without opening a browser tab,
like the Gemini desktop overlay: a small floating icon that opens a compact chat box.

## Goals
- JARVIS server starts automatically (systemd user service, restarts on crash).
- A floating round JARVIS icon (~64 px, glowing blue ring) appears after login, always on top,
  draggable, position remembered.
- Clicking the icon opens a compact chat box (~420x600) next to it showing the existing chat page.
- Box buttons: minimize (back to the icon, chat kept), fit to screen (toggle maximize), quit
  (closes widget only; server keeps running; relaunch from the app menu "JARVIS").

## Non-goals
- No changes to the chatbot itself (Claude CLI brain, page).
- No login-screen display; autologin stays off (icon appears after login).
- No Wayland support (WaylandEnable=false on this Jetson).

## Constraints
- Jetson Orin Nano, Ubuntu 24.04 arm64, GNOME 46 on X11.
- Use what is installed: system python3 + GTK 3 + WebKit2 4.1 (PyGObject). No new downloads.

## Approaches
1. **GTK 3 + WebKit2 window (chosen):** native, already installed, light; X11 gives keep-above,
   undecorated, positioning and shaped/transparent windows.
2. Electron: needs Node and ~200 MB of runtime; heavy for an 8 GB Jetson.
3. GNOME Shell extension: tied to shell versions, harder to maintain and debug.

## Design
- `desktop/jarvis_widget.py` (system python3): one Gtk.Window that switches between
  icon mode (64x64, transparent, drawn ring with cairo) and box mode (custom header bar
  with _ / fit / x, WebKit view of http://localhost:8000). The web view is created once and
  kept, so the chat survives minimize.
- Click vs drag: press+move > 4 px = drag (begin_move_drag); release without move = open.
- Position stored in `~/.config/jarvis/widget.json`.
- If the server is not up yet, the box shows a "starting..." retry until it is.
- `~/.config/systemd/user/jarvis.service` runs `.venv/bin/python main.py`; enabled for
  default.target. `~/.config/autostart/jarvis-widget.desktop` starts the widget at login;
  `~/.local/share/applications/jarvis.desktop` lets the user relaunch it.
- `desktop/install.sh` installs/updates both and is safe to re-run.

## Left to the builder
Exact sizes, colours (reuse page palette), icon drawing details.
