#!/bin/bash
# Double-click launcher for the Stem Splitter backend (macOS).
# If double-clicking does nothing, grant execute permission once:
#   chmod +x start_server.command

cd "$(dirname "$0")"

if [ ! -d .venv ]; then
  echo "ERROR: .venv not found. Run the Backend Setup steps in README.md first."
  read -r -p "Press Enter to close..."
  exit 1
fi

source .venv/bin/activate
echo "Starting Stem Splitter backend at http://127.0.0.1:8000 (Ctrl+C to stop)"
uvicorn main:app --reload

# Keep the window open if uvicorn exits with an error.
read -r -p "Server stopped. Press Enter to close..."
