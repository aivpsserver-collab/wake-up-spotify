#!/bin/bash
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
base=https://raw.githubusercontent.com/aivpsserver-collab/wake-up-spotify/fa7b59ae0870c51db347b5fcc2262ad36497e124
for file in install.sh spotify.sh wekker.py; do
 wget -O "$tmp/$file" "$base/$file"
done
bash "$tmp/install.sh"
