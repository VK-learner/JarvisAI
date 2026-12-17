#!/usr/bin/env bash
# Starts JARVIS and opens it in the browser. Stop with Ctrl+C.
cd "$(dirname "$0")"
systemctl is-active --quiet ollama || echo "Warning: Ollama is not running. Start it: sudo systemctl start ollama"
( sleep 3; xdg-open http://localhost:8000 >/dev/null 2>&1 ) &
exec .venv/bin/python main.py
