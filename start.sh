#!/bin/bash
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
base=https://raw.githubusercontent.com/aivpsserver-collab/wake-up-spotify/1bd39064d516f5b1d2821200934f0d79eb10f35a
for file in install.sh spotify.sh wekker.py agenda.py week.html; do
 wget -O "$tmp/$file" "$base/$file"
done
MORGEN_REV="${base##*/}" bash "$tmp/install.sh"
