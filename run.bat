@echo off
cd /d "%~dp0"
set CUDA_VISIBLE_DEVICES=
echo Installing/updating requirements (CPU-only, no PyTorch)...
pip install -r requirements.txt
pip install --no-deps rapidocr
echo.
echo Starting University Gate Vehicle Security (CPU mode)...
echo Open http://localhost:8000 in your browser once you see "Application startup complete".
python backend\main.py
pause
