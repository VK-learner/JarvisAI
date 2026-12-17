#!/usr/bin/env bash
# Sets up JARVIS to start by itself: the server as a background service, the floating icon at login.
# Safe to run again (it just updates everything).
set -euo pipefail
DIR="$(cd "$(dirname "$0")/.." && pwd)"

# 1. Server: systemd user service
mkdir -p ~/.config/systemd/user
cp "$DIR/desktop/jarvis.service" ~/.config/systemd/user/jarvis.service
systemctl --user daemon-reload
systemctl --user enable jarvis.service
systemctl --user restart jarvis.service

# 1b. Speech recognition on the GPU (only if whisper.cpp was built: scripts/build_whisper_gpu.sh)
if [ -x ~/src/whisper.cpp/build/bin/whisper-server ]; then
  cp "$DIR/desktop/jarvis-whisper.service" ~/.config/systemd/user/jarvis-whisper.service
  systemctl --user daemon-reload
  systemctl --user enable jarvis-whisper.service
  systemctl --user restart jarvis-whisper.service
fi

# 1c. Voice on the GPU (only if its environment exists: scripts/setup_voice_gpu.sh)
if [ -x ~/src/jarvis-voice-gpu/bin/python ]; then
  cp "$DIR/desktop/jarvis-voice.service" ~/.config/systemd/user/jarvis-voice.service
  systemctl --user daemon-reload
  systemctl --user enable jarvis-voice.service
  systemctl --user restart jarvis-voice.service
fi

# 2. Floating icon: start at login + "JARVIS" entry in the app menu
for dest in ~/.config/autostart ~/.local/share/applications; do
  mkdir -p "$dest"
  cat > "$dest/jarvis-widget.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=JARVIS
Comment=Floating JARVIS chat icon
Exec=/usr/bin/python3 $DIR/desktop/jarvis_widget.py
Icon=utilities-terminal
Terminal=false
Categories=Utility;
X-GNOME-Autostart-enabled=true
X-GNOME-Autostart-Delay=3
DESKTOP
done

echo "JARVIS server: $(systemctl --user is-active jarvis.service) (starts at login: $(systemctl --user is-enabled jarvis.service))"
echo "GPU speech recognition: $(systemctl --user is-active jarvis-whisper.service 2>/dev/null || true)"
echo "GPU voice: $(systemctl --user is-active jarvis-voice.service 2>/dev/null || true)"
echo "Floating icon starts at login. Start it now: open 'JARVIS' from the app menu."
