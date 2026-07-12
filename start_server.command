#!/bin/bash
# Double-click launcher for Stem Splitter (macOS).
# Starts BOTH the backend (port 8000) and the web dashboard (port 3000).
# If double-clicking does nothing, grant execute permission once:
#   chmod +x start_server.command

cd "$(dirname "$0")"

if [ ! -d .venv ]; then
  echo "ERROR: .venv not found. Run the Backend Setup steps in README.md first."
  read -r -p "Press Enter to close..."
  exit 1
fi

# --- Web dashboard (background) ---------------------------------------------
if ! command -v npm >/dev/null 2>&1; then
  echo "WARNING: npm not found — starting the backend only."
  echo "Install Node.js to get the web dashboard at http://localhost:3000."
else
  if [ ! -d client/node_modules ]; then
    echo "First run: installing web dashboard dependencies (one time, ~a minute)..."
    (cd client && npm install)
  fi
  (cd client && npm run dev > ../next-dev.log 2>&1) &
  WEB_PID=$!
  trap 'kill "$WEB_PID" 2>/dev/null' EXIT
  echo "Web dashboard starting at http://localhost:3000 (log: next-dev.log)"
fi

# --- Backend (foreground, so the first-boot API key prompt can be answered) --
source .venv/bin/activate
echo "Starting Stem Splitter backend at http://127.0.0.1:8000 (Ctrl+C to stop both)"
uvicorn main:app --reload

# Keep the window open if uvicorn exits with an error.
read -r -p "Server stopped. Press Enter to close..."
