#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$ROOT_DIR/.venv"
REQUIREMENTS_FILE="$ROOT_DIR/requirements.txt"
REQUIREMENTS_HASH_FILE="$VENV_DIR/.requirements.sha256"

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 is required but was not found in PATH." >&2
  exit 1
fi

if [ ! -d "$VENV_DIR" ]; then
  echo "Creating virtual environment in $VENV_DIR"
  python3 -m venv "$VENV_DIR"
fi

# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"

if [ ! -x "$VENV_DIR/bin/pip" ]; then
  python -m ensurepip --upgrade
fi

current_requirements_hash="$(shasum -a 256 "$REQUIREMENTS_FILE" | awk '{print $1}')"
installed_requirements_hash=""

if [ -f "$REQUIREMENTS_HASH_FILE" ]; then
  installed_requirements_hash="$(cat "$REQUIREMENTS_HASH_FILE")"
fi

if [ ! -x "$VENV_DIR/bin/uvicorn" ] || [ "$current_requirements_hash" != "$installed_requirements_hash" ]; then
  echo "Installing backend dependencies"
  python -m pip install -r "$REQUIREMENTS_FILE"
  printf '%s' "$current_requirements_hash" > "$REQUIREMENTS_HASH_FILE"
fi

cd "$ROOT_DIR"

# --- Embedding server (separate process, never reloads) ---
EMBEDDING_SERVER_LOG="$ROOT_DIR/embedding_server.log"
echo "Starting embedding server (logs → $EMBEDDING_SERVER_LOG)"
python backend/embedding_server.py > "$EMBEDDING_SERVER_LOG" 2>&1 &
EMBEDDING_SERVER_PID=$!

cleanup() {
  echo "Stopping embedding server (PID $EMBEDDING_SERVER_PID)…"
  kill "$EMBEDDING_SERVER_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

# Wait up to 90s for embedding server to be ready (first run downloads model)
echo "Waiting for embedding server to be ready…"
for i in $(seq 1 90); do
  if curl -sf http://127.0.0.1:8001/health > /dev/null 2>&1; then
    echo "Embedding server ready (${i}s)"
    break
  fi
  if ! kill -0 "$EMBEDDING_SERVER_PID" 2>/dev/null; then
    echo "Embedding server exited unexpectedly. Check $EMBEDDING_SERVER_LOG" >&2
    exit 1
  fi
  sleep 1
done

# --- Main app (with --reload for development) ---
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
