#!/usr/bin/env bash
set -euo pipefail

base_url="${1:-}"
if [ -z "$base_url" ]; then
  printf "Usage: %s https://your-docos-host.example.com\n" "$0"
  exit 2
fi

base_url="${base_url%/}"

check() {
  local label="$1"
  local path="$2"
  local expected="$3"
  local url="${base_url}${path}"

  printf "Checking %s... " "$label"
  body="$(curl --fail --silent --show-error --location --max-time 20 "$url")"
  if printf "%s" "$body" | grep -Fq "$expected"; then
    printf "PASS\n"
  else
    printf "FAIL\n"
    printf "Expected to find: %s\n" "$expected"
    printf "URL: %s\n" "$url"
    exit 1
  fi
}

check_setup() {
  local url="${base_url}/setup"
  local status

  printf "Checking setup access... "
  status="$(curl --silent --show-error --location --max-time 20 --output /dev/null --write-out "%{http_code}" "$url")"
  if [ "$status" = "404" ]; then
    printf "PASS (admin-only)\n"
    return
  fi
  if [ "$status" = "200" ]; then
    check "setup content" "/setup" "Production security"
    return
  fi
  printf "FAIL\nExpected HTTP 404 (production) or 200 (local/public setup), got %s\n" "$status"
  exit 1
}

check "health" "/health" '"service":"docos"'
check "dashboard" "/" "DocOS"
check_setup
check "convert" "/pdf-converter" "Convert a PDF"
check "rotate" "/rotate-pdf" "Rotate pages"
check "crop" "/crop-pdf" "Crop a PDF"
check "metadata" "/metadata-pdf" "Edit metadata"
check "number" "/page-numbers" "Number pages"
check "clean" "/clean-pdf" "Clean a PDF"
check "text" "/pdf-to-text" "Extract the text"
check "forms" "/fill-pdf" "Fill a form"
check "ocr" "/ocr-pdf" "Make a scan searchable"
check "flatten" "/flatten-pdf" "Flatten a PDF"
check "redact" "/redact-pdf" "Redact a PDF"
# A copy without free limits has no Pro page and opens Batch instead.
tools="$(curl --fail --silent --show-error --max-time 20 "${base_url}/api/tools")"
if [[ "$tools" == *'"/pro"'* ]]; then
  check "pro" "/pro" "DocOS Pro"
fi

printf "DocOS smoke test passed for %s\n" "$base_url"
