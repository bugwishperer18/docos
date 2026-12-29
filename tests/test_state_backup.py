import importlib.util
import json
import os
import shutil
import sqlite3
import subprocess
import tarfile
import tempfile
from pathlib import Path
from unittest import TestCase, main, skipUnless
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


backup_state = load_script("backup_state")
restore_state = load_script("restore_state")


class StateBackupTests(TestCase):
    def test_backup_and_restore_verify_sqlite_state(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            databases = {}
            env = {}
            for name, (env_name, _default) in backup_state.DATABASES.items():
                path = root / f"live-{name}.sqlite3"
                with sqlite3.connect(path) as connection:
                    connection.execute("CREATE TABLE state (value TEXT NOT NULL)")
                    connection.execute("INSERT INTO state(value) VALUES (?)", (name,))
                databases[name] = path
                env[env_name] = str(path)

            with patch.dict(os.environ, env, clear=False):
                backup_dir = backup_state.create_backup(root / "backups")
                manifest = json.loads((backup_dir / "manifest.json").read_text(encoding="utf-8"))
                self.assertTrue(all(item["status"] == "backed_up" for item in manifest["databases"].values()))

                with sqlite3.connect(databases["licenses"]) as connection:
                    connection.execute("UPDATE state SET value = 'changed'")
                restore_state.restore_backup(backup_dir)

            with sqlite3.connect(databases["licenses"]) as connection:
                restored = connection.execute("SELECT value FROM state").fetchone()[0]
            self.assertEqual(restored, "licenses")

    def test_restore_rejects_modified_backup(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "licenses.sqlite3"
            with sqlite3.connect(source) as connection:
                connection.execute("CREATE TABLE state (value TEXT)")
            with patch.dict(os.environ, {"DOCOS_LICENSE_DB": str(source)}, clear=False):
                backup_dir = backup_state.create_backup(root / "backups")
                backup_file = backup_dir / "licenses.sqlite3"
                backup_file.write_bytes(backup_file.read_bytes() + b"tampered")
                with self.assertRaisesRegex(ValueError, "Checksum mismatch"):
                    restore_state.restore_backup(backup_dir)

    @skipUnless(shutil.which("git"), "git is not installed")
    def test_git_ignores_backups_saved_in_the_checkout(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "licenses.sqlite3"
            with sqlite3.connect(source) as connection:
                connection.execute("CREATE TABLE state (value TEXT)")
            checkout = root / "checkout"
            subprocess.run(["git", "init", "--quiet", str(checkout)], check=True)
            shutil.copy(ROOT / ".gitignore", checkout)
            with patch.dict(os.environ, {"DOCOS_LICENSE_DB": str(source)}, clear=False):
                backup_dir = backup_state.create_backup(checkout / "backups")
            for name in (f"{backup_dir.name}.tar.gz", "backups/state.tar.gz", "state.tgz", "state.tar", "state.tar.xz"):
                with tarfile.open(checkout / name, "w") as archive:
                    archive.add(backup_dir, backup_dir.name)
            for name in (f"{backup_dir.name}.gpg", "state.tgz.gpg", "state.zip.gpg", "state.txz", "state.tbz2", "state.7z", "licenses.sqlite3.gz"):
                (checkout / name).write_bytes(b"packed")

            status = subprocess.run(
                ["git", "status", "--porcelain", "--untracked-files=all"],
                cwd=checkout, check=True, capture_output=True, text=True,
            )
            self.assertEqual(status.stdout.splitlines(), ["?? .gitignore"])


if __name__ == "__main__":
    main()
