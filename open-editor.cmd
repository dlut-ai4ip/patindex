@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
    python tools\editor.py
) else (
    py -3 tools\editor.py
)
if errorlevel 1 pause
