@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 enepo_workspace.py
) else (
  python enepo_workspace.py
)
if errorlevel 1 pause
