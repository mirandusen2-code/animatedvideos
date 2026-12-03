#!/usr/bin/env bash
# Render every unique pose of the film (resumable: existing PNGs are skipped). Usage: ./render_all.sh <out_dir>
cd "$(dirname "$0")"
python3 scene.py "$1" --keys > /dev/null 2>&1
echo "DONE $(ls "$1" | wc -l)"
