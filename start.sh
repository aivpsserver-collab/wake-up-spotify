#!/bin/bash
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
base=https://raw.githubusercontent.com/aivpsserver-collab/wake-up-spotify/812a1c9167c7191d2007f88975d7b9c19c63889e
for file in install.sh spotify.sh wekker.py agenda.py week.html; do
 wget -O "$tmp/$file" "$base/$file"
done
bash "$tmp/install.sh"
