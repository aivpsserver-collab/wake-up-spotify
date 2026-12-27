#!/bin/bash
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
base=https://raw.githubusercontent.com/aivpsserver-collab/wake-up-spotify/681f123b3229458bda1849ea7d8b06f125994ac2
for file in install.sh spotify.sh wekker.py agenda.py week.html muziek.py music.html; do
 wget -O "$tmp/$file" "$base/$file"
done
MORGEN_REV="${base##*/}" bash "$tmp/install.sh"
