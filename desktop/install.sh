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
echo "Floating icon starts at login. Start it now: open 'JARVIS' from the app menu."
