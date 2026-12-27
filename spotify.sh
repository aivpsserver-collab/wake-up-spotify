#!/bin/bash
set -eu
if ! command -v spotify >/dev/null && ! [ -x /snap/bin/spotify ]; then
 sudo apt-get install -y snapd
 sudo systemctl enable --now snapd.socket
 sudo snap wait system seed.loaded
 sudo snap install spotify
fi
app=$(command -v spotify || echo /snap/bin/spotify)
mkdir -p "$HOME/.config/autostart"
printf '[Desktop Entry]\nName=Spotify voor Ochtendwekker\nType=Application\nExec=%s\n' "$app" > "$HOME/.config/autostart/wekker-spotify.desktop"
nohup "$app" >/dev/null 2>&1 &
echo "Log in bij Spotify en speel een nummer af op deze laptop. Pauzeer daarna."
