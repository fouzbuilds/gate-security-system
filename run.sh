#!/bin/bash
# University Gate - launcher (Linux). Run ./setup.sh once first (./setup.sh --gpu for NVIDIA GPU acceleration).
# The AI uses a GPU automatically when one is usable and falls back to the CPU otherwise.
# Force the CPU with UGV_DEVICE=cpu in ugv.env.
cd "$(dirname "$0")"

if [ ! -x .venv/bin/python ]; then
  echo ".venv not found - running setup first ..."
  ./setup.sh || exit 1
fi

echo "Starting University Gate Vehicle Security..."
echo "Open http://localhost:8000 once you see 'Application startup complete'."
exec .venv/bin/python backend/main.py
