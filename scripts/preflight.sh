#!/usr/bin/env bash
set -u

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR" || exit 1

failures=0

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

section() {
  printf "\n== %s ==\n" "$1"
}

pass() {
  printf "PASS %s\n" "$1"
}

fail() {
  printf "FAIL %s\n" "$1"
  failures=$((failures + 1))
}

run_check() {
  local label="$1"
  shift
  if "$@"; then
    pass "$label"
  else
    fail "$label"
  fi
}

section "Python checks"
if PYTHON_BIN="$(detect_python)"; then
  pass "Python dependencies available at $PYTHON_BIN"
  run_check "Unit tests" "$PYTHON_BIN" -m unittest discover -s tests -p "test_*.py"
  run_check "Python compile" env PYTHONPYCACHEPREFIX=/tmp/docos-pycache "$PYTHON_BIN" -m py_compile app.py orderly_bundle.py pdf_pages.py text_shapes.py gunicorn.conf.py scripts/isolated_processor.py scripts/backup_state.py scripts/restore_state.py
else
  fail "Python dependencies available"
fi

section "JavaScript checks"
if command -v node >/dev/null 2>&1; then
  js_failed=0
  for file in static/*.js scripts/*.mjs; do
    if ! node --check "$file"; then
      js_failed=1
    fi
  done
  if [ "$js_failed" -eq 0 ]; then
    pass "JavaScript syntax"
  else
    fail "JavaScript syntax"
  fi
else
  fail "Node.js available for JavaScript syntax checks"
fi

section "Repository checks"
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  pass "Git repository initialized"
else
  fail "Git repository initialized"
fi

if [ -n "$(git remote get-url origin 2>/dev/null)" ]; then
  pass "GitHub origin remote configured"
else
  fail "GitHub origin remote configured"
fi

if [ -z "$(git status --short)" ]; then
  pass "Working tree clean"
else
  fail "Working tree clean"
fi

section "Publish readiness"
if [ -f ".github/workflows/ci.yml" ]; then
  pass "GitHub Actions CI present"
else
  fail "GitHub Actions CI present"
fi

if [ -f "render.yaml" ] && [ -f "Dockerfile" ] && [ -f "Procfile" ]; then
  pass "Deployment files present"
else
  fail "Deployment files present"
fi

if [ -x "scripts/smoke_test.sh" ]; then
  pass "Smoke test script present"
else
  fail "Smoke test script present"
fi

printf "\n"
if [ "$failures" -eq 0 ]; then
  printf "DocOS preflight passed.\n"
else
  printf "DocOS preflight found %s issue(s).\n" "$failures"
fi

exit "$failures"
