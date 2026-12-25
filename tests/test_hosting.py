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

    def export(self, address, client=None, name="a.pdf"):
        """One export through Render's proxies, whose last forwarded address is the same for every visitor."""
        headers = {"X-Forwarded-For": f"{address}, 172.71.0.1, 10.20.0.5"}
        if address:
            headers["CF-Connecting-IP"] = address
        return (client or docos.app.test_client()).post(
            "/rotate/build", data={"pdf": (make_pdf(), name), "rotation": "90"}, headers=headers,
            environ_base={"REMOTE_ADDR": "10.20.0.5"},
        )

    def public_host(self, browsers=2, exports=2):
        environment = patch.dict(os.environ, {"RENDER": "true", "DOCOS_ISOLATE_PROCESSING": "0"})
        environment.start()
        self.addCleanup(environment.stop)
        for name in ("DOCOS_SERVER_QUOTAS_ENABLED", "DOCOS_FREE_LIMITS"):
            os.environ.pop(name, None)
        for name, value in (("FREE_BROWSERS_PER_ADDRESS", browsers), ("FREE_EXPORTS_PER_DAY", exports)):
            limit = patch.object(docos, name, value)
            limit.start()
            self.addCleanup(limit.stop)

    def test_refusing_the_quota_cookie_does_not_avoid_the_daily_limit(self):
        self.public_host()
        responses = [self.export("8.8.0.1") for _ in range(3)]
        self.assertEqual([response.status_code for response in responses], [200, 200, 429])
        self.assertIn("allow them", responses[-1].get_data(as_text=True))

    def test_people_sharing_an_address_do_not_lock_out_each_other_or_anyone_else(self):
        self.public_host()
        colleague = docos.app.test_client()
        self.assertEqual(self.export("8.8.0.1", colleague).status_code, 200)
        self.assertEqual([self.export("8.8.0.1").status_code for _ in range(2)], [200, 429])
        self.assertEqual(self.export("8.8.0.1", colleague).status_code, 200)
        self.assertEqual(self.export("8.8.0.2").status_code, 200)
        # Moving to a full network does not interrupt a browser that has already exported today.
        traveller = docos.app.test_client()
        self.assertEqual([self.export(address, traveller).status_code for address in ("8.8.0.3", "8.8.0.1", "8.8.0.3")], [200, 200, 429])

    def test_failed_exports_give_the_address_its_place_back(self):
        self.public_host(browsers=1)
        self.assertEqual([self.export("8.8.0.1", name="a.txt").status_code for _ in range(3)], [400] * 3)
        self.assertEqual([self.export("8.8.0.1").status_code for _ in range(2)], [200, 429])

    def test_client_address_ignores_what_a_visitor_can_forge(self):
        def address(remote, headers=None, **environment):
            with patch.dict(os.environ, environment), \
                    docos.app.test_request_context("/", headers=headers, environ_base={"REMOTE_ADDR": remote}):
                return docos._client_address()

        forged = {"CF-Connecting-IP": "8.8.0.9", "True-Client-IP": "8.8.0.9", "X-Forwarded-For": "8.8.0.9"}
        self.assertEqual(address("8.8.0.1", forged), "8.8.0.1")
        self.assertEqual(address("10.0.0.5", {"CF-Connecting-IP": "8.8.0.1"}, RENDER="true"), "8.8.0.1")
        # Without a trustworthy address nobody shares a count by accident.
        self.assertIsNone(address("10.0.0.5", {"X-Forwarded-For": "8.8.0.9"}, RENDER="true"))
        self.assertIsNone(address("10.0.0.5", {"CF-Connecting-IP": "not an address"}, RENDER="true"))
        self.assertIsNone(address("127.0.0.1"))
        self.assertEqual(address("2606:4700:1:2:3:4:5:6"), address("2606:4700:1:2::9"))
        self.assertNotEqual(address("2606:4700:1:2::9"), address("2606:4700:1:3::9"))
        self.assertEqual(address("::ffff:8.8.0.1"), "8.8.0.1")

    def test_each_visitor_on_render_has_their_own_request_and_sign_in_limits(self):
        self.public_host()

        def visit(address, method="GET", path="/privacy"):
            return self.client.open(
                path, method=method, environ_base={"REMOTE_ADDR": "10.20.0.5"},
                headers={"CF-Connecting-IP": address, "X-Forwarded-For": f"{address}, 172.71.0.1, 10.20.0.5"},
            ).status_code

        with patch.object(docos, "RATE_LIMIT_REQUESTS", 2), patch.object(docos, "AUTH_RATE_LIMIT_REQUESTS", 2), \
                patch.object(docos.time, "time", return_value=1_800_000_000):
            self.assertEqual([visit("8.8.0.1") for _ in range(3)], [200, 200, 429])
            self.assertEqual(visit("8.8.0.2"), 200)
            sign_ins = [visit("8.8.0.1", "POST", "/admin/login") for _ in range(3)]
            self.assertEqual((sign_ins[1] == 429, sign_ins[2]), (False, 429))
            self.assertNotEqual(visit("8.8.0.2", "POST", "/admin/login"), 429)

    def test_visiting_pages_does_not_reset_the_sign_in_limit(self):
        with patch.object(docos, "AUTH_RATE_LIMIT_REQUESTS", 1), patch.object(docos.time, "time", return_value=1_800_000_000), \
                patch.object(docos.secrets, "randbelow", return_value=0):  # Clean up old counts on every request.
            first = self.client.post("/admin/login").status_code
            self.client.get("/privacy")
            second = self.client.post("/admin/login").status_code
        self.assertNotEqual(first, 429)
        self.assertEqual(second, 429)

    def test_rate_limit_tells_people_on_a_home_network_apart(self):
        with patch.object(docos, "RATE_LIMIT_REQUESTS", 1), patch.object(docos.time, "time", return_value=1_800_000_000):
            codes = [self.client.get("/privacy", environ_base={"REMOTE_ADDR": address}).status_code
                     for address in ("192.168.1.2", "192.168.1.2", "192.168.1.3")]
        self.assertEqual(codes, [200, 429, 200])

    def test_quota_records_hold_no_address_and_only_the_current_day(self):
        self.public_host()
        docos._reserve_export_quota("2000-01-01", "old", "8.8.0.1")
        self.export("8.8.0.1")
        with docos._sqlite_connection(docos.QUOTA_DB_PATH) as connection:
            rows = connection.execute("SELECT * FROM export_quotas").fetchall()
        self.assertEqual({row[0] for row in rows}, {docos.date.today().isoformat()})
        self.assertEqual(len(rows), 2)
        self.assertNotIn("8.8.0.1", str(rows))
        self.assertIn("network address", self.client.get("/privacy").get_data(as_text=True))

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
