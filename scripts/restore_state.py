#!/usr/bin/env python3
"""Verify and restore a DocOS operational-state backup."""

import argparse
import hashlib
import json
import os
import sqlite3
import tempfile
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


def restore_backup(backup_dir):
    source_dir = Path(backup_dir).expanduser().resolve()
    manifest = json.loads((source_dir / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("format") != 1:
        raise ValueError("Unsupported backup format.")

    for name, details in manifest.get("databases", {}).items():
        if details.get("status") != "backed_up" or name not in DATABASES:
            continue
        source = (source_dir / details["file"]).resolve()
        if source.parent != source_dir or not source.is_file():
            raise ValueError(f"Unsafe or missing backup file for {name}.")
        if sha256(source) != details["sha256"]:
            raise ValueError(f"Checksum mismatch for {name}.")
        with sqlite3.connect(f"file:{source}?mode=ro", uri=True) as check_db:
            if check_db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError(f"SQLite integrity check failed for {name}.")

        env_name, default = DATABASES[name]
        destination = Path(os.environ.get(env_name, default)).expanduser().resolve()
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_suffix(destination.suffix + ".restore")
        temporary.unlink(missing_ok=True)
        with sqlite3.connect(f"file:{source}?mode=ro", uri=True) as source_db:
            with sqlite3.connect(temporary) as destination_db:
                source_db.backup(destination_db)
        temporary.chmod(0o600)
        temporary.replace(destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup_dir", help="Backup directory containing manifest.json")
    parser.add_argument("--confirm", action="store_true", help="Required acknowledgement that DocOS is stopped")
    args = parser.parse_args()
    if not args.confirm:
        parser.error("Stop DocOS, then pass --confirm to overwrite configured databases.")
    restore_backup(args.backup_dir)
    print("DocOS state restored. Start the service and verify /health and the admin dashboard.")


if __name__ == "__main__":
    main()
