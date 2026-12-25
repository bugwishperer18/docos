#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

detect_python() {
  local candidates=()
  if [ -n "${DOCOS_PYTHON:-}" ]; then
    candidates+=("$DOCOS_PYTHON")
  fi
  candidates+=(python3 /usr/bin/python3)

  local candidate
  for candidate in "${candidates[@]}"; do
    if command -v "$candidate" >/dev/null 2>&1 && "$candidate" - <<'PY' >/dev/null 2>&1
import docx
import flask
import PIL
import pypdf
import pypdfium2
import reportlab
PY
    then
      command -v "$candidate"
      return 0
    fi
  done
  return 1
}

usage() {
  printf "Usage: %s https://github.com/YOUR_ACCOUNT/docos.git\n" "$0"
}

remote_url="${1:-}"
if [ -z "$remote_url" ]; then
  usage
  exit 2
fi

case "$remote_url" in
  https://github.com/*/*.git|git@github.com:*/*.git)
    ;;
  *)
    printf "Remote must be a GitHub repository URL ending in .git.\n"
    usage
    exit 2
    ;;
esac

printf "Running local quality checks before publishing...\n"
PYTHON_BIN="$(detect_python)" || {
  printf "Could not find a Python interpreter with DocOS dependencies installed. Install requirements or set DOCOS_PYTHON=/path/to/python.\n"
  exit 1
}
printf "Using Python at %s\n" "$PYTHON_BIN"
"$PYTHON_BIN" -m unittest discover -s tests -p "test_*.py"
env PYTHONPYCACHEPREFIX=/tmp/docos-pycache "$PYTHON_BIN" -m py_compile app.py orderly_bundle.py pdf_pages.py

if [ -n "$(git status --short)" ]; then
  printf "Commit or stash local changes before publishing.\n"
  git status --short
  exit 1
fi

if git remote get-url origin >/dev/null 2>&1; then
  current_origin="$(git remote get-url origin)"
  if [ "$current_origin" != "$remote_url" ]; then
    printf "Updating origin remote.\n"
    git remote set-url origin "$remote_url"
  fi
else
  printf "Adding origin remote.\n"
  git remote add origin "$remote_url"
fi

printf "Pushing main to GitHub...\n"
git push -u origin main

printf "DocOS published to %s\n" "$remote_url"
