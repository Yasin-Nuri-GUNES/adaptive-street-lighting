@echo off
rem Double-click to open the live view.
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (python -m adaptive_lighting %*) else (py -3 -m adaptive_lighting %*)
if errorlevel 1 (
  echo.
  echo Program baslatilamadi. Python 3.10 veya ustu kurulu olmali: https://www.python.org/downloads/
  pause
)
