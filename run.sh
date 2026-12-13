#!/usr/bin/env bash
# Sets up and starts GridSentry on macOS or Linux: virtual environment, dependencies,
# database seed, then the API and the dashboard. Safe to re-run; finished steps are skipped.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
backend="$root/backend"
frontend="$root/frontend"
venv="$backend/.venv"
dashboard_url="http://localhost:5173"

fail() {
  echo "error: $*" >&2
  exit 1
}

# The pinned numpy and torch have wheels for Python 3.10 to 3.12, not 3.13 yet.
find_python() {
  for candidate in python3.12 python3.11 python3.10 python3; do
    if command -v "$candidate" >/dev/null 2>&1 &&
      "$candidate" -c 'import sys; sys.exit(0 if (3, 10) <= sys.version_info[:2] <= (3, 12) else 1)'; then
      echo "$candidate"
      return
    fi
  done
  fail "GridSentry needs Python 3.10, 3.11 or 3.12 (e.g. 'brew install python@3.12' or 'sudo apt install python3.12-venv')."
}

check_macos() {
  [ "$(uname -s)" = "Darwin" ] || return 0
  if [ "$(uname -m)" != "arm64" ]; then
    fail "The pinned PyTorch has no build for Intel Macs. Use Docker instead: docker compose up --build"
  fi
  # XGBoost and LightGBM load libomp at import time on macOS.
  if ! { command -v brew >/dev/null 2>&1 && brew list libomp >/dev/null 2>&1; }; then
    fail "XGBoost and LightGBM need OpenMP on macOS. Install it with 'brew install libomp', then run this again."
  fi
}

open_browser() {
  if [ -n "${CI:-}" ]; then
    return # no browser on a CI runner
  elif command -v open >/dev/null 2>&1 && [ "$(uname -s)" = "Darwin" ]; then
    open "$dashboard_url"
  elif command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$dashboard_url" >/dev/null 2>&1 || true
  else
    echo "Open $dashboard_url in your browser."
  fi
}

command -v npm >/dev/null 2>&1 || fail "Node.js 20 or newer is needed for the dashboard (https://nodejs.org)."
check_macos

if [ ! -x "$venv/bin/python" ]; then
  python="$(find_python)"
  echo "Creating backend virtual environment with $python..."
  "$python" -m venv "$venv" || fail "Could not create the virtual environment. On Debian/Ubuntu, install python3-venv."
fi
venv_python="$venv/bin/python"

echo "Installing backend dependencies..."
if [ "$(uname -s)" = "Linux" ]; then
  # The default Linux torch wheel bundles CUDA (several GB); the models train on the CPU.
  "$venv_python" -m pip install -q torch==2.5.1 --index-url https://download.pytorch.org/whl/cpu
fi
"$venv_python" -m pip install -q -r "$backend/requirements.txt"

if [ ! -f "$backend/artifacts/gridsentry.db" ]; then
  echo "Seeding database and training models (first run, a few minutes)..."
  (cd "$backend" && "$venv_python" seed.py)
fi

if [ ! -d "$frontend/node_modules" ]; then
  echo "Installing frontend dependencies..."
  (cd "$frontend" && npm install)
fi

# Stop both servers when this script exits or Ctrl+C is pressed.
stop_servers() {
  trap - EXIT INT TERM
  kill $(jobs -p) 2>/dev/null || true
  wait 2>/dev/null || true
  exit
}
trap stop_servers EXIT INT TERM

echo "Starting backend on http://127.0.0.1:8000 ..."
(cd "$backend" && exec "$venv_python" -m uvicorn app.main:app --host 127.0.0.1 --port 8000) &

echo "Starting frontend on $dashboard_url ..."
(cd "$frontend" && exec npm run dev) &

sleep 4
open_browser
echo "GridSentry is running. Press Ctrl+C to stop it."
wait
