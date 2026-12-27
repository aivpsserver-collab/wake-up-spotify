#!/bin/bash
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
base=https://raw.githubusercontent.com/aivpsserver-collab/wake-up-spotify/b9e3316a8c5cce3d74b0ded09c280cede0af628a
for file in install.sh wekker.py agenda.py week.html muziek.py music.html; do
 wget -O "$tmp/$file" "$base/$file"
done
MORGEN_REV="${base##*/}" bash "$tmp/install.sh"
