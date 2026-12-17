#!/usr/bin/env bash
# Starts JARVIS and opens it in the browser. Stop with Ctrl+C.
cd "$(dirname "$0")"
command -v claude >/dev/null || [ -x ~/.local/bin/claude ] || echo "Warning: Claude CLI not found. JARVIS needs it: https://claude.com/claude-code"
( sleep 3; xdg-open http://localhost:8000 >/dev/null 2>&1 ) &
exec .venv/bin/python main.py
