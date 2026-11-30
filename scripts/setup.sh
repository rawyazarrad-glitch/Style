#!/usr/bin/env bash
# One-time setup for the style skill. Safe to run again: prints READY when everything is in place.
set -e
cd "$(dirname "$0")/.."

if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1; then
  echo "NEED_FFMPEG: install ffmpeg (Mac: brew install ffmpeg, Windows: winget install ffmpeg, Linux: sudo apt install ffmpeg)"; exit 1
fi

PYBIN=.venv/bin/python; [ -x .venv/Scripts/python.exe ] && PYBIN=.venv/Scripts/python.exe

check() { "$PYBIN" -c "import mediapipe, cv2, PIL, numpy; from PIL import features; import sys; sys.exit(0 if features.check('raqm') else 3)"; }

if [ -x "$PYBIN" ] && check 2>/dev/null; then "$PYBIN" scripts/fetch_assets.py || exit 1; echo READY; exit 0; fi

if [ ! -x "$PYBIN" ]; then
  PY=""
  for v in python3.12 python3.11 python3.13 python3.10 python3 python; do
    if command -v "$v" >/dev/null 2>&1 && "$v" -c 'import sys; sys.exit(0 if sys.version_info[:2] >= (3, 10) else 1)' 2>/dev/null; then PY="$v"; break; fi
  done
  if [ -z "$PY" ]; then echo "NEED_PYTHON: install Python 3.10-3.12 (python.org/downloads), then run this again"; exit 1; fi
  "$PY" -m venv .venv
  PYBIN=.venv/bin/python; [ -x .venv/Scripts/python.exe ] && PYBIN=.venv/Scripts/python.exe
fi

"$PYBIN" -m pip install -q --upgrade pip
"$PYBIN" -m pip install -q -r requirements.txt
"$PYBIN" scripts/fetch_assets.py || exit 1

set +e; check; rc=$?; set -e
if [ $rc -eq 3 ]; then
  echo "NEED_FRIBIDI: Arabic text shaping needs FriBiDi (Mac: brew install fribidi, Linux: sudo apt install libfribidi0), then run this again"; exit 1
elif [ $rc -ne 0 ]; then
  echo "SETUP_FAILED: the Python packages did not install"; exit 1
fi
echo READY
