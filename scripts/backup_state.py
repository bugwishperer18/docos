#!/usr/bin/env python3
"""Create consistent SQLite backups of DocOS operational state."""

import argparse
import hashlib
import json
import os
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path


TEMP_ROOT = Path(tempfile.gettempdir())
DATABASES = {
    "licenses": ("DOCOS_LICENSE_DB", str(TEMP_ROOT / "docos-licenses.sqlite3")),
    "analytics": ("DOCOS_ANALYTICS_DB", str(TEMP_ROOT / "docos-analytics.sqlite3")),
    "rate-limit": ("DOCOS_RATE_LIMIT_DB", str(TEMP_ROOT / "docos-rate-limit.sqlite3")),
    "quotas": ("DOCOS_QUOTA_DB", str(TEMP_ROOT / "docos-quotas.sqlite3")),
}


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def create_backup(output_root):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    destination = Path(output_root).expanduser().resolve() / f"docos-state-{stamp}"
    destination.mkdir(parents=True, mode=0o700)
    manifest = {"created_at": stamp, "format": 1, "databases": {}}

    for name, (env_name, default) in DATABASES.items():
        source = Path(os.environ.get(env_name, default)).expanduser()
        if not source.is_file():
            manifest["databases"][name] = {"status": "missing"}
            continue
        backup_path = destination / f"{name}.sqlite3"
        with sqlite3.connect(f"file:{source.resolve()}?mode=ro", uri=True) as source_db:
            with sqlite3.connect(backup_path) as backup_db:
                source_db.backup(backup_db)
        backup_path.chmod(0o600)
        manifest["databases"][name] = {
            "status": "backed_up",
            "file": backup_path.name,
            "sha256": sha256(backup_path),
        }

    manifest_path = destination / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    manifest_path.chmod(0o600)
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, help="Parent directory for the timestamped backup")
    args = parser.parse_args()
    destination = create_backup(args.output)
    print(destination)


if __name__ == "__main__":
    main()
