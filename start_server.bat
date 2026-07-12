@echo off
rem Double-click launcher for the Stem Splitter backend (Windows).

cd /d "%~dp0"

if not exist .venv (
  echo ERROR: .venv not found. Run the Backend Setup steps in README.md first.
  pause
  exit /b 1
)

call .venv\Scripts\activate
echo Starting Stem Splitter backend at http://127.0.0.1:8000 (Ctrl+C to stop)
uvicorn main:app --reload

pause
