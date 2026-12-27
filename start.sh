#!/bin/bash
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
base=https://raw.githubusercontent.com/aivpsserver-collab/wake-up-spotify/185308ca50baff308d4da97cbac49d4a98d1fd28
for file in install.sh spotify.sh wekker.py agenda.py week.html; do
 wget -O "$tmp/$file" "$base/$file"
done
MORGEN_REV="${base##*/}" bash "$tmp/install.sh"
