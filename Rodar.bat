@echo off
cd /d "%~dp0"
if exist "venv\Scripts\pythonw.exe" (
    start "" "venv\Scripts\pythonw.exe" "script_download_youtube.py"
) else if exist "venv\Scripts\python.exe" (
    "venv\Scripts\python.exe" "script_download_youtube.py"
) else (
    python "script_download_youtube.py"
)
