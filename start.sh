#!/usr/bin/env bash
# ==============================================================================
# Molecular Reaction Workbench - Single Startup Script
# Starts both FastAPI Backend (port 8000) and Vite React Frontend (port 5173).
# Press Ctrl+C to gracefully shut down both services.
# ==============================================================================

set -eo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$PROJECT_ROOT/backend"
FRONTEND_DIR="$PROJECT_ROOT/frontend"

BACKEND_HOST="${BACKEND_HOST:-127.0.0.1}"
BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_HOST="${FRONTEND_HOST:-127.0.0.1}"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"

# Text formatting
BOLD="\033[1m"
GREEN="\033[0;32m"
CYAN="\033[0;36m"
YELLOW="\033[0;33m"
RED="\033[0;31m"
DIM="\033[2m"
RESET="\033[0m"

echo -e "${BOLD}${CYAN}"
echo "  __  __       _                  _             "
echo " |  \/  | ___ | | ___  ___ _   _ | | __ _ _ __  "
echo " | |\/| |/ _ \| |/ _ \/ __| | | || |/ _\` | '__| "
echo " | |  | | (_) | |  __/ (__| |_| || | (_| | |    "
echo " |_|  |_|\___/|_|\___|\___|\__,_(_)_|\__,_|_|    "
echo "    Reaction Simulation & 3D Pathway Workbench   "
echo -e "${RESET}"

# 1. Resolve Python interpreter
PYTHON_BIN=""
if [ -n "$VIRTUAL_ENV" ] && [ -x "$VIRTUAL_ENV/bin/python3" ]; then
  PYTHON_BIN="$VIRTUAL_ENV/bin/python3"
elif [ -x "$BACKEND_DIR/venv/bin/python3" ]; then
  PYTHON_BIN="$BACKEND_DIR/venv/bin/python3"
elif [ -x "$PROJECT_ROOT/venv/bin/python3" ]; then
  PYTHON_BIN="$PROJECT_ROOT/venv/bin/python3"
elif command -v python3 >/dev/null 2>&1; then
  PYTHON_BIN="$(command -v python3)"
else
  echo -e "${RED}[ERROR] python3 could not be found. Please install Python 3.12+.${RESET}"
  exit 1
fi

echo -e "${DIM}Using Python:${RESET} $PYTHON_BIN ($($PYTHON_BIN --version 2>&1))"

# Check Python dependencies
if ! "$PYTHON_BIN" -c "import fastapi, uvicorn" >/dev/null 2>&1; then
  echo -e "${RED}[ERROR] Required Python packages (fastapi, uvicorn) missing for $PYTHON_BIN.${RESET}"
  echo -e "Run: pip install -r backend/requirements.txt"
  exit 1
fi

# 2. Check Node & npm
if ! command -v npm >/dev/null 2>&1; then
  echo -e "${RED}[ERROR] npm is not installed or not in PATH. Please install Node.js (v18+).${RESET}"
  exit 1
fi

if [ ! -d "$FRONTEND_DIR/node_modules" ]; then
  echo -e "${YELLOW}[!] frontend/node_modules not found. Installing frontend dependencies...${RESET}"
  (cd "$FRONTEND_DIR" && npm install)
fi

# 3. Port conflict check and release helper
kill_port_if_busy() {
  local port="$1"
  local name="$2"
  local pids
  pids=$(lsof -ti :"$port" 2>/dev/null || true)
  if [ -n "$pids" ]; then
    echo -e "${YELLOW}[!] Port $port ($name) is currently busy (PID: $pids). Terminating existing process...${RESET}"
    kill $pids 2>/dev/null || true
    sleep 0.5
    # Force kill if still holding port
    local pids_remaining
    pids_remaining=$(lsof -ti :"$port" 2>/dev/null || true)
    if [ -n "$pids_remaining" ]; then
      kill -9 $pids_remaining 2>/dev/null || true
      sleep 0.5
    fi
  fi
}

kill_port_if_busy "$BACKEND_PORT" "Backend"
kill_port_if_busy "$FRONTEND_PORT" "Frontend"

# Process trackers
BACKEND_PID=""
FRONTEND_PID=""
CLEANED_UP=0

cleanup() {
  if [ "$CLEANED_UP" -eq 1 ]; then
    return
  fi
  CLEANED_UP=1
  trap - SIGINT SIGTERM EXIT

  echo ""
  echo -e "${YELLOW}[*] Shutting down Molecular Reaction Workbench servers...${RESET}"

  # Terminate frontend process and any child processes
  if [ -n "$FRONTEND_PID" ] && kill -0 "$FRONTEND_PID" 2>/dev/null; then
    pkill -P "$FRONTEND_PID" 2>/dev/null || true
    kill "$FRONTEND_PID" 2>/dev/null || true
  fi

  # Terminate backend process and any uvicorn reloader child processes
  if [ -n "$BACKEND_PID" ] && kill -0 "$BACKEND_PID" 2>/dev/null; then
    pkill -P "$BACKEND_PID" 2>/dev/null || true
    kill "$BACKEND_PID" 2>/dev/null || true
  fi

  # Port release verification
  local backend_pids
  backend_pids=$(lsof -ti :"$BACKEND_PORT" 2>/dev/null || true)
  if [ -n "$backend_pids" ]; then
    kill -9 $backend_pids 2>/dev/null || true
  fi

  local frontend_pids
  frontend_pids=$(lsof -ti :"$FRONTEND_PORT" 2>/dev/null || true)
  if [ -n "$frontend_pids" ]; then
    kill -9 $frontend_pids 2>/dev/null || true
  fi

  echo -e "${GREEN}[✓] All servers stopped cleanly.${RESET}"
  exit 0
}

trap cleanup SIGINT SIGTERM EXIT

# 4. Start Backend
echo -e "${CYAN}[1/2] Starting FastAPI backend on http://${BACKEND_HOST}:${BACKEND_PORT}...${RESET}"
cd "$PROJECT_ROOT"
"$PYTHON_BIN" -m uvicorn app.main:app \
  --app-dir backend \
  --host "$BACKEND_HOST" \
  --port "$BACKEND_PORT" \
  --reload &
BACKEND_PID=$!

# Wait for backend health endpoint to respond
RETRIES=20
BACKEND_READY=0
while [ $RETRIES -gt 0 ]; do
  if curl -s "http://${BACKEND_HOST}:${BACKEND_PORT}/api/v1/health" >/dev/null 2>&1; then
    BACKEND_READY=1
    break
  fi
  sleep 0.5
  RETRIES=$((RETRIES - 1))
done

if [ $BACKEND_READY -eq 1 ]; then
  echo -e "${GREEN}[✓] Backend is ready!${RESET}"
else
  echo -e "${YELLOW}[!] Backend taking longer to initialize, continuing...${RESET}"
fi

# 5. Start Frontend
echo -e "${CYAN}[2/2] Starting Vite React frontend on http://${FRONTEND_HOST}:${FRONTEND_PORT}...${RESET}"
cd "$FRONTEND_DIR"
npm run dev -- --host "$FRONTEND_HOST" --port "$FRONTEND_PORT" &
FRONTEND_PID=$!

echo ""
echo -e "${BOLD}================================================================${RESET}"
echo -e "  ${GREEN}${BOLD}Molecular Reaction Workbench is running!${RESET}"
echo -e "  ${BOLD}Frontend:${RESET}     ${CYAN}http://${FRONTEND_HOST}:${FRONTEND_PORT}${RESET}"
echo -e "  ${BOLD}Backend API:${RESET}  ${CYAN}http://${BACKEND_HOST}:${BACKEND_PORT}${RESET}"
echo -e "  ${BOLD}API Docs:${RESET}     ${CYAN}http://${BACKEND_HOST}:${BACKEND_PORT}/api/v1/docs${RESET}"
echo -e "  ${BOLD}API Health:${RESET}   ${CYAN}http://${BACKEND_HOST}:${BACKEND_PORT}/api/v1/health${RESET}"
echo -e "${BOLD}================================================================${RESET}"
echo -e "${DIM}Press Ctrl+C to stop both servers.${RESET}"
echo ""

# Keep running in foreground and wait for processes
wait "$FRONTEND_PID" "$BACKEND_PID" 2>/dev/null || true
