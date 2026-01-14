@echo off
cd /d "%~dp0"
echo Starting GesturePilot...
.venv-win\Scripts\python.exe scripts\run_with_preview.py
pause
