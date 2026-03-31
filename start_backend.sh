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
exec uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
