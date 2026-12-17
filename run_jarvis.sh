#!/usr/bin/env bash
# Opens JARVIS. If the background service is running, just opens the page; otherwise starts the server here (Ctrl+C stops it).
cd "$(dirname "$0")"
if systemctl --user is-active --quiet jarvis.service; then
  xdg-open http://localhost:8000 >/dev/null 2>&1
  exit 0
fi
command -v claude >/dev/null || [ -x ~/.local/bin/claude ] || echo "Warning: Claude CLI not found. JARVIS needs it: https://claude.com/claude-code"
( sleep 3; xdg-open http://localhost:8000 >/dev/null 2>&1 ) &
exec .venv/bin/python main.py
