#!/bin/bash
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
base=https://raw.githubusercontent.com/aivpsserver-collab/wake-up-spotify/c2e4eadde3fee93e6e53c1bd468be8ae83a38659
for file in install.sh spotify.sh wekker.py; do
 wget -O "$tmp/$file" "$base/$file"
done
bash "$tmp/install.sh"
