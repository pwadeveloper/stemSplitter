@echo off
rem Double-click launcher for Stem Splitter (Windows).
rem Starts BOTH the backend (port 8000) and the web dashboard (port 3000).

cd /d "%~dp0"

if not exist .venv (
  echo ERROR: .venv not found. Run the Backend Setup steps in README.md first.
  pause
  exit /b 1
)

rem --- Web dashboard (separate window) ---------------------------------------
where npm >nul 2>nul
if errorlevel 1 (
  echo WARNING: npm not found - starting the backend only.
  echo Install Node.js to get the web dashboard at http://localhost:3000.
) else (
  if not exist client\node_modules (
    echo First run: installing web dashboard dependencies - one time, about a minute...
    pushd client
    call npm install
    popd
  )
  start "Stem Splitter Web UI (close this window to stop it)" cmd /k "cd /d "%~dp0client" && npm run dev"
  echo Web dashboard starting at http://localhost:3000 in its own window.
)

rem --- Backend (this window, so the first-boot API key prompt can be answered) -
call .venv\Scripts\activate
echo Starting Stem Splitter backend at http://127.0.0.1:8000 (Ctrl+C to stop)
uvicorn main:app --reload

pause
