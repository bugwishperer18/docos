#!/usr/bin/env bash
set -euo pipefail

python3 - <<'PY'
import secrets

values = {
    "DOCOS_SECRET_KEY": secrets.token_urlsafe(48),
    "DOCOS_ADMIN_TOKEN": secrets.token_urlsafe(40),
    "DOCOS_ANALYTICS_TOKEN": secrets.token_urlsafe(40),
}

for name, value in values.items():
    print(f"{name}={value}")
PY
