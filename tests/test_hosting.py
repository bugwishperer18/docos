import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from io import BytesIO
from pathlib import Path
from unittest import TestCase, main
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_app import docos, make_pdf  # noqa: E402 - sets the test environment before importing the app


class HostingTests(TestCase):
    def setUp(self):
        self.client = docos.app.test_client()
        for path in (docos.RATE_LIMIT_DB_PATH, docos.QUOTA_DB_PATH):
            Path(path).unlink(missing_ok=True)
        docos._rate_db_ready = docos._quota_db_ready = False
        slots = tempfile.TemporaryDirectory()
        self.addCleanup(slots.cleanup)
        slot_dir = patch.object(docos, "JOB_SLOT_DIR", slots.name)
        slot_dir.start()
        self.addCleanup(slot_dir.stop)

    def test_extra_jobs_are_refused_quickly_and_keep_their_quota(self):
        environment = {"DOCOS_ISOLATE_PROCESSING": "1", "DOCOS_SERVER_QUOTAS_ENABLED": "1"}
        with patch.dict(os.environ, environment), patch.object(docos, "MAX_CONCURRENT_JOBS", 1):
            with docos._job_slot() as available:
                self.assertTrue(available)
                export = self.client.post("/rotate/build", data={"pdf": (make_pdf(), "a.pdf")})
                preview = self.client.post("/pdf/preview-pages", data={"pdf": (make_pdf(), "a.pdf")})
            after = self.client.post("/rotate/build", data={"pdf": (make_pdf(), "a.pdf"), "rotation": "90"})
        self.assertEqual(export.status_code, 503)
        self.assertEqual(export.headers["Retry-After"], "15")
        self.assertIn(b"busy", export.data)
        self.assertIn("busy", preview.get_json()["error"])
        self.assertEqual(after.status_code, 200)
        with docos._sqlite_connection(docos.QUOTA_DB_PATH) as connection:
            self.assertEqual(connection.execute("SELECT SUM(count) FROM export_quotas").fetchone()[0], 1)

    def test_previews_and_inspections_do_not_use_the_export_quota(self):
        with patch.dict(os.environ, {"DOCOS_SERVER_QUOTAS_ENABLED": "1"}), patch.object(docos, "FREE_EXPORTS_PER_DAY", 1):
            for path in ("/redact/preview", "/forms/inspect", "/metadata/inspect", "/pdf/preview-pages") * 2:
                response = self.client.post(path, data={"pdf": (make_pdf(), "a.pdf")})
                self.assertNotEqual(response.status_code, 429, path)
            export = self.client.post("/rotate/build", data={"pdf": (make_pdf(), "a.pdf"), "rotation": "90"})
        self.assertEqual(export.status_code, 200)

    def test_engines_do_not_receive_the_app_python_path(self):
        command = [sys.executable, "-c", "import os; print(os.environ.get('PYTHONPATH'))"]
        with patch.dict(os.environ, {"PYTHONPATH": "/app/libraries"}):
            self.assertEqual(docos._run_external_command(command, timeout=20).stdout.strip(), "None")

    def test_running_out_of_memory_is_explained(self):
        with patch.object(docos, "_rotated_pdf", side_effect=MemoryError):
            response = self.client.post("/rotate/build", data={"pdf": (make_pdf(), "a.pdf"), "rotation": "90"})
        self.assertEqual(response.status_code, 400)
        self.assertIn(b"needs more memory", response.data)

    def test_rasterized_pages_are_embedded_without_being_decoded(self):
        with patch.object(docos, "ImageReader", side_effect=AssertionError("page was decoded")):
            output = docos._rasterized_pdf_bytes(make_pdf(pages=2).getvalue(), 1.5, 80)
        self.assertEqual(len(docos.PdfReader(BytesIO(output)).pages), 2)

    def test_copy_does_not_promise_local_processing(self):
        for path in ("/pro", "/pdf-converter"):
            page = self.client.get(path).get_data(as_text=True).lower()
            self.assertNotIn("processed locally", page)
            self.assertNotIn("local processing", page)

    def test_silent_connections_do_not_freeze_the_site(self):
        root = Path(docos.__file__).parent
        servers = {
            "python app.py": [sys.executable, "app.py"],
            "gunicorn": [sys.executable, "-m", "gunicorn", "--config", "gunicorn.conf.py", "app:app"],
        }
        for name, command in servers.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as state, socket.socket() as probe:
                probe.bind(("127.0.0.1", 0))
                port = probe.getsockname()[1]
                probe.close()
                environment = {
                    **os.environ,
                    "HOST": "127.0.0.1",
                    "PORT": str(port),
                    "DOCOS_WEB_WORKERS": "1",
                    "DOCOS_RATE_LIMIT_DB": f"{state}/rate.db",
                }
                server = subprocess.Popen(command, cwd=root, env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                try:
                    for _ in range(100):
                        try:
                            silent = socket.create_connection(("127.0.0.1", port), timeout=1)
                            break
                        except OSError:
                            time.sleep(0.2)
                    else:
                        self.fail("The server did not start")
                    with silent, urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=20) as response:
                        self.assertEqual(response.status, 200)
                finally:
                    server.terminate()
                    server.wait(timeout=30)

    def test_site_vouches_for_the_android_app(self):
        properties = Path(docos.app.root_path, "android/gradle.properties").read_text(encoding="utf-8")
        self.assertIn(f"docosUrl=https://{docos.ANDROID_APP_HOST}\n", properties)
        with patch.dict(os.environ, {"DOCOS_ALLOWED_HOSTS": docos.ANDROID_APP_HOST}):
            response = self.client.get("/.well-known/assetlinks.json", headers={"Host": docos.ANDROID_APP_HOST})
        self.assertEqual(self.client.get("/.well-known/assetlinks.json").status_code, 404)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/json")
        self.assertEqual(response.cache_control.max_age, 86400)
        target = response.get_json()[0]["target"]
        response.close()
        build = Path(docos.app.root_path, "android/app/build.gradle.kts").read_text(encoding="utf-8")
        self.assertIn(f'applicationId = "{target["package_name"]}"', build)
        self.assertRegex(target["sha256_cert_fingerprints"][0], r"^([0-9A-F]{2}:){31}[0-9A-F]{2}$")


if __name__ == "__main__":
    main()
