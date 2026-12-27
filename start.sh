#!/bin/bash
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
base=https://raw.githubusercontent.com/aivpsserver-collab/wake-up-spotify/c53e9f208025fd663fc83ecf2cc70d1f8f0f4bed
for file in install.sh spotify.sh wekker.py agenda.py week.html; do
 wget -O "$tmp/$file" "$base/$file"
done
bash "$tmp/install.sh"
