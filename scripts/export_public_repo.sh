#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -ne 1 ]; then
  echo "Usage: bash scripts/export_public_repo.sh /path/to/new-public-repo" >&2
  exit 1
fi

SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TARGET_DIR="$1"

mkdir -p "$TARGET_DIR"

copy_path() {
  local relative_path="$1"
  local source_path="$SOURCE_DIR/$relative_path"
  local target_path="$TARGET_DIR/$relative_path"

  if [ ! -e "$source_path" ]; then
    return 0
  fi

  mkdir -p "$(dirname "$target_path")"
  cp -R "$source_path" "$target_path"
}

PUBLIC_PATHS=(
  ".github"
  ".gitignore"
  ".nvmrc"
  ".python-version"
  ".env.example"
  "CHANGELOG.md"
  "CODE_OF_CONDUCT.md"
  "CONTRIBUTING.md"
  "GOVERNANCE.md"
  "LICENSE"
  "README.md"
  "ROADMAP.md"
  "SECURITY.md"
  "api_models.py"
  "app.py"
  "backend"
  "components.json"
  "docs"
  "index.html"
  "package.json"
  "postcss.config.js"
  "requirements.txt"
  "scripts/__init__.py"
  "scripts/export_public_repo.sh"
  "scripts/extraer_subrayados.py"
  "scripts/run_backend_tests.sh"
  "src"
  "start_backend.sh"
  "tailwind.config.js"
  "tests"
  "tsconfig.json"
  "tsconfig.node.json"
  "vite.config.ts"
  "yarn.lock"
)

for path in "${PUBLIC_PATHS[@]}"; do
  copy_path "$path"
done

find "$TARGET_DIR" \
  \( -name "__pycache__" -o -name "*.pyc" -o -name ".DS_Store" \) \
  -exec rm -rf {} +

echo "Exported public repository skeleton to: $TARGET_DIR"
