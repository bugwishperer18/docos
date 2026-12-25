import hashlib
import hmac
import os
import runpy
import stat
import sys
import tempfile
import time
import zipfile
from io import BytesIO
from pathlib import Path
from unittest import TestCase, main
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_app import docos, make_pdf  # noqa: E402 - sets the test environment before importing the app

EPS = b"%!PS-Adobe-3.0 EPSF-3.0\n%%BoundingBox: 0 0 10 10\n%%EndComments\nshowpage\n"
ROOT = Path(__file__).resolve().parent.parent


def office_package(*names):
    output = BytesIO()
    with zipfile.ZipFile(output, "w") as package:
        for name in names:
            package.writestr(name, "x")
    output.seek(0)
    return output


class SecurityTests(TestCase):
    def setUp(self):
        self.client = docos.app.test_client()
        for path in (docos.RATE_LIMIT_DB_PATH, docos.QUOTA_DB_PATH):
            Path(path).unlink(missing_ok=True)
        docos._rate_db_ready = docos._quota_db_ready = False

    def test_previews_and_metadata_inspection_are_isolated_without_using_quota(self):
        environment = {"DOCOS_ISOLATE_PROCESSING": "1", "DOCOS_SERVER_QUOTAS_ENABLED": "1"}
        with patch.dict(os.environ, environment):
            for path in ("/pdf/preview-pages", "/metadata/inspect"):
                response = self.client.post(path, data={"pdf": (make_pdf(), "a.pdf")})
                self.assertEqual(response.status_code, 200, path)
                self.assertEqual(response.headers.get("X-DocOS-Processor-Isolation"), "process", path)
                self.assertNotIn("docos_quota", response.headers.get("Set-Cookie", ""))

    def test_webhooks_without_a_secret_are_refused_everywhere(self):
        event = {"type": "checkout.session.completed", "data": {"object": {"id": "cs_forged"}}}
        with patch.dict(os.environ):
            os.environ.pop("DOCOS_STRIPE_WEBHOOK_SECRET", None)
            os.environ.pop("DOCOS_LEMONSQUEEZY_WEBHOOK_SECRET", None)
            for provider in ("stripe", "lemonsqueezy"):
                self.assertEqual(self.client.post(f"/api/webhooks/{provider}", json=event).status_code, 503)
        self.assertIsNone(docos._payment_event_by_provider_id("stripe", "cs_forged"))

    def test_signed_webhook_with_unexpected_body_is_a_client_error(self):
        for body in (b"[1]", b"\xff\xfe"):
            timestamp = str(int(time.time()))
            signature = hmac.new(b"whsec", timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
            with patch.dict(os.environ, {"DOCOS_STRIPE_WEBHOOK_SECRET": "whsec"}):
                response = self.client.post(
                    "/api/webhooks/stripe", data=body, headers={"Stripe-Signature": f"t={timestamp},v1={signature}"}
                )
            self.assertEqual(response.status_code, 400)

    def test_unknown_host_names_are_refused_on_local_copies(self):
        for host in ("attacker.example", "attacker.example:5001", "localhost.attacker.example"):
            self.assertEqual(self.client.get("/", headers={"Host": host}).status_code, 400, host)
        for host in ("localhost:5001", "127.0.0.1:5001", "192.168.1.20", "[::1]:5001", "nas:5001", "nas.local"):
            self.assertEqual(self.client.get("/", headers={"Host": host}).status_code, 200, host)

    def test_configured_host_names_are_accepted(self):
        with patch.dict(os.environ, {"DOCOS_ALLOWED_HOSTS": "docs.example.org"}):
            self.assertTrue(docos._host_allowed("docs.example.org"))
            self.assertFalse(docos._host_allowed("attacker.example"))
        with patch.dict(os.environ, {"DOCOS_PUBLIC_URL": "https://public.example.org"}):
            self.assertTrue(docos._host_allowed("public.example.org"))
        with patch.dict(os.environ, {"FLASK_ENV": "production"}):
            self.assertTrue(docos._host_allowed("anything.example"))

    def test_timed_out_job_stops_its_engine(self):
        with tempfile.TemporaryDirectory() as tmp:
            pid_file = Path(tmp) / "pid"
            engine = Path(tmp) / "ocrmypdf"
            engine.write_text(f"#!/bin/sh\necho $$ > {pid_file}\nexec sleep 60\n", encoding="utf-8")
            engine.chmod(engine.stat().st_mode | stat.S_IXUSR)
            environment = {"DOCOS_ISOLATE_PROCESSING": "1", "PATH": f"{tmp}{os.pathsep}{os.environ['PATH']}"}
            # The child's own engine limit is far longer, so the parent's deadline is what ends this job.
            real_environment = docos._processor_environment
            with (
                patch.dict(os.environ, environment),
                patch.object(docos, "PROCESSOR_TIMEOUT_SECONDS", 6),
                patch.object(
                    docos,
                    "_processor_environment",
                    side_effect=lambda workspace: {**real_environment(workspace), "DOCOS_PROCESSOR_TIMEOUT_SECONDS": "165"},
                ),
            ):
                response = self.client.post("/ocr/build", data={"pdf": (make_pdf(), "a.pdf")})
            self.assertEqual(response.status_code, 503)
            pid = int(pid_file.read_text(encoding="utf-8"))
            for _ in range(20):
                try:
                    os.kill(pid, 0)
                except ProcessLookupError:
                    break
                state = Path(f"/proc/{pid}/stat")
                if state.exists() and state.read_text(encoding="utf-8").rsplit(")", 1)[1].split()[0] == "Z":
                    break
                time.sleep(0.1)
            else:
                self.fail("The OCR engine was still running after its job timed out.")

    def test_images_in_unlisted_formats_are_refused(self):
        with self.assertRaises(Exception):
            docos._open_uploaded_image(BytesIO(EPS))
        requests = (
            ("/image-to-pdf/build", {"images": (BytesIO(EPS), "photo.png")}),
            ("/stamp/build", {"pdf": (make_pdf(), "a.pdf"), "stamp_type": "image", "stamp_image": (BytesIO(EPS), "s.png")}),
            ("/sign/build", {"pdf": (make_pdf(), "a.pdf"), "signature_image": (BytesIO(EPS), "s.png")}),
        )
        for path, data in requests:
            with patch("PIL.EpsImagePlugin.Ghostscript", side_effect=AssertionError("Ghostscript ran")) as ghostscript:
                self.assertEqual(self.client.post(path, data=data).status_code, 400, path)
            ghostscript.assert_not_called()

    def test_office_content_must_match_its_extension(self):
        def check(content, suffix):
            upload = type("Upload", (), {"stream": BytesIO(content)})()
            docos._validate_office_content(upload, suffix)
            self.assertEqual(upload.stream.tell(), 0)

        check(office_package("[Content_Types].xml", "word/document.xml").getvalue(), ".docx")
        check(office_package("[Content_Types].xml", "ppt/presentation.xml").getvalue(), ".pptx")
        check(docos.OLE_FILE_SIGNATURE + b"rest", ".doc")
        for content, suffix in (
            (office_package("mimetype", "content.xml").getvalue(), ".docx"),
            (office_package("mimetype", "[Content_Types].xml", "word/document.xml").getvalue(), ".docx"),
            (b"<html></html>", ".doc"),
            (b"plain", ".pptx"),
        ):
            with self.assertRaises(ValueError):
                check(content, suffix)

    def test_malformed_credentials_do_not_cause_server_errors(self):
        self.assertEqual(self.client.get("/admin/licenses", headers={"X-DocOS-Admin-Token": "\u00e9"}).status_code, 404)
        self.assertLess(self.client.post("/api/license/verify", json=[1]).status_code, 500)
        self.assertLess(self.client.post("/api/license/status", json={"token": 5}).status_code, 500)

    def test_unexpected_errors_hide_internal_details(self):
        message = docos._friendly_error_message(FileNotFoundError(2, "No such file", "/var/data/docos/licenses.sqlite3"))
        self.assertNotIn("/var/data", message)
        self.assertEqual(docos._friendly_error_message(ValueError("Choose a file.")), "Choose a file.")

    def test_changing_the_admin_token_ends_admin_sessions(self):
        with patch.dict(os.environ, {"DOCOS_ADMIN_TOKEN": "first-token"}):
            self.client.get("/admin/login")
            with self.client.session_transaction() as session:
                csrf = session["docos_csrf_token"]
            self.client.post("/admin/login", data={"csrf_token": csrf, "admin_token": "first-token"})
            self.assertEqual(self.client.get("/admin/licenses").status_code, 200)
        with patch.dict(os.environ, {"DOCOS_ADMIN_TOKEN": "second-token"}):
            self.assertEqual(self.client.get("/admin/licenses").status_code, 404)

    def test_gunicorn_shares_one_key_between_workers_outside_production(self):
        with patch.dict(os.environ):
            for name in ("DOCOS_SECRET_KEY", "SECRET_KEY", "FLASK_ENV", "RENDER", "RENDER_SERVICE_ID"):
                os.environ.pop(name, None)
            runpy.run_path(str(ROOT / "gunicorn.conf.py"))
            self.assertGreater(len(os.environ["DOCOS_SECRET_KEY"]), 40)
            os.environ.pop("DOCOS_SECRET_KEY")
            os.environ["FLASK_ENV"] = "production"
            runpy.run_path(str(ROOT / "gunicorn.conf.py"))
            self.assertNotIn("DOCOS_SECRET_KEY", os.environ)

    def test_container_isolates_document_jobs_by_default(self):
        dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("DOCOS_ISOLATE_PROCESSING=1", dockerfile)
        self.assertIn("DOCOS_PROCESSOR_LIMITS=1", dockerfile)
        with patch.dict(os.environ, {"DOCOS_PROCESSOR_LIMITS": "1"}):
            self.assertEqual(docos._processor_environment("/tmp/job")["DOCOS_PROCESSOR_LIMITS_ENABLED"], "1")

    def test_local_install_is_private_to_the_computer(self):
        compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
        self.assertIn('"127.0.0.1:${DOCOS_PORT:-5001}:5001"', compose)
        self.assertIn("read_only: true", compose)
        self.assertNotIn("volumes:", compose)


if __name__ == "__main__":
    main()
