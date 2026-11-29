@echo off
cd /d "%~dp0"
rem The AI uses a GPU automatically when one is usable, otherwise the CPU. Force CPU with UGV_DEVICE=cpu in ugv.env.
rem GPU users: create an empty file named .gpu (see docs\GPU.md) so the CPU onnxruntime is not installed over the GPU one.
echo Installing/updating requirements (no PyTorch)...
if exist .gpu (
  findstr /v /b "onnxruntime" requirements.txt > "%TEMP%\ugv_req.txt"
  pip install -r "%TEMP%\ugv_req.txt"
) else (
  pip install -r requirements.txt
)
pip install --no-deps rapidocr
echo.
echo Starting University Gate Vehicle Security...
echo Open http://localhost:8000 in your browser once you see "Application startup complete".
python backend\main.py
pause
