#!/bin/bash
# University Gate - CPU-only launcher (Linux). Run ./setup.sh once first.
cd "$(dirname "$0")"
export CUDA_VISIBLE_DEVICES=""      # never use a GPU, even if one exists

if [ ! -x .venv/bin/python ]; then
  echo ".venv not found - running setup first ..."
  ./setup.sh || exit 1
fi

echo "Starting University Gate Vehicle Security (CPU mode)..."
echo "Open http://localhost:8000 once you see 'Application startup complete'."
exec .venv/bin/python backend/main.py
