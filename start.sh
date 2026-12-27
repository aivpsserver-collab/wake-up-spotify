#!/bin/bash
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
base=https://raw.githubusercontent.com/aivpsserver-collab/wake-up-spotify/0dd6c3a959569a1d29e4ed4811d21ce5fa13965d
for file in install.sh wekker.py agenda.py week.html muziek.py music.html; do
 wget -O "$tmp/$file" "$base/$file"
done
MORGEN_REV="${base##*/}" bash "$tmp/install.sh"
