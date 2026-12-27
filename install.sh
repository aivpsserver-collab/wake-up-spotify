#!/bin/bash
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
if [ "$EUID" = 0 ]; then echo "Start zonder sudo als aangemelde gebruiker."; exit 1; fi
sudo apt-get update
sudo apt-get install -y python3 mpv espeak-ng playerctl curl python3-qrcode python3-pil avahi-daemon avahi-utils libnss-mdns
sudo systemctl enable --now avahi-daemon || echo "mDNS niet actief. IP-toegang blijft beschikbaar."
dir="$HOME/.local/share/wake-up-spotify"
mkdir -p "$dir" "$HOME/.config/systemd/user" "$HOME/.local/share/applications"
cd "$dir"
cp "$src/wekker.py" wekker.new
python3 -m py_compile wekker.new
python3 -m py_compile "$src/agenda.py" "$src/muziek.py"
cp "$src/muziek.py" "$src/music.html" "$src/agenda.py" "$src/week.html" .
if [[ "${MORGEN_REV:-}" =~ ^[0-9a-f]{40}$ ]]; then
    sed -i "/id=.versionBadge./s|</span>| · ${MORGEN_REV:0:7}</span>|" week.html
fi
mv wekker.new wekker.py
cat > "$HOME/.config/systemd/user/wekker.service" <<'EOF'
[Unit]
Description=Ochtendwekker
[Service]
ExecStart=/usr/bin/python3 "%h/.local/share/wake-up-spotify/agenda.py"
Restart=on-failure
RestartSec=5
[Install]
WantedBy=default.target
EOF
cat > "$HOME/.local/share/applications/wekker.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Ochtendwekker
Icon=alarm
Exec=xdg-open http://localhost:8765
Categories=Utility;
EOF
systemctl --user daemon-reload
systemctl --user enable wekker.service
systemctl --user restart wekker.service
for i in {1..15}; do
 if curl --noproxy "*" -fs http://127.0.0.1:8765/version >/dev/null; then
 echo "Open http://localhost:8765"
 xdg-open "http://localhost:8765/?update=$(date +%s)" || true
 old="$HOME/.config/autostart/wekker-spotify.desktop"
 if [ -f "$old" ] && grep -qx "Name=Spotify voor Ochtendwekker" "$old"; then
   mv -n "$old" "$old.disabled"
 fi
 echo "Muziekspeler: http://127.0.0.1:8765/music"
 exit 0
 fi
 sleep 1
done
journalctl --user -u wekker.service -n 15 --no-pager
exit 1
