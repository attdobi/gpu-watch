#!/bin/bash
set -eu
cd "$(dirname "$0")"
[ "$(uname -s)" = Darwin ] || { echo "Run this on your Mac"; exit 1; }
mkdir -p "$HOME/Projects"
target="$HOME/Projects/gpu-watch"
if [ -e "$target" ]; then echo "Existing folder left untouched. To retry setup, run bash ~/Projects/gpu-watch/install.sh"; exit 1; fi
git clone "$PWD/gpu-watch.bundle" "$target"
cd "$target"
git remote remove origin
bash install.sh
