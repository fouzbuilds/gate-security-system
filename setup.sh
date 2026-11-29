#!/bin/bash
# University Gate - one-time setup (Linux). Default = CPU; ./setup.sh --gpu installs the NVIDIA GPU runtime (docs/GPU.md). Creates a private virtual environment in .venv
# so nothing is installed system-wide.   Usage:  ./setup.sh
set -e
cd "$(dirname "$0")"

PY=${PYTHON:-python3}
$PY -c "import sys; assert sys.version_info >= (3,10), 'Python 3.10+ is required'"
if ! $PY -c "import venv, ensurepip" 2>/dev/null; then
  echo "Python venv support is missing. Install it with:  sudo apt install python3-venv python3-pip"
  exit 1
fi

echo "[1/3] Creating virtual environment (.venv) ..."
$PY -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip -q

if [ "$1" = "--gpu" ]; then
  echo "[2/3] Installing requirements with the GPU runtime (onnxruntime-gpu) ..."
  grep -v '^onnxruntime' requirements.txt > .req-nogpu.tmp
  pip install -r .req-nogpu.tmp && rm -f .req-nogpu.tmp
  pip install "onnxruntime-gpu>=1.19" && touch .gpu
else
  echo "[2/3] Installing requirements (CPU runtime; no PyTorch, no CUDA needed) ..."
  pip install -r requirements.txt
fi
pip install --no-deps rapidocr

echo "[3/3] Downloading the OCR model (needs internet this one time) ..."
python download_models.py || echo "!! OCR model download failed. Connect to the internet and run:  .venv/bin/python download_models.py"

echo
echo "Setup finished.  Start the app with:  ./run.sh   (or press F5 in VS Code)"
