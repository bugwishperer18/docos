import os
import json
import re
import tempfile
import time
import zipfile
from datetime import date
from io import BytesIO
from pathlib import Path
from unittest import TestCase, main
from unittest.mock import patch

os.environ.setdefault("DOCOS_SECRET_KEY", "test-secret")
os.environ.setdefault("DOCOS_ADMIN_TOKEN", "test-admin-token")
os.environ.setdefault("DOCOS_ANALYTICS_TOKEN", "test-analytics-token")
os.environ["DOCOS_ANALYTICS_ENABLED"] = "0"
os.environ["DOCOS_LICENSE_DB"] = "/tmp/docos-test-licenses.sqlite3"
os.environ["DOCOS_ANALYTICS_DB"] = "/tmp/docos-test-analytics.sqlite3"
os.environ["DOCOS_RATE_LIMIT_DB"] = "/tmp/docos-test-rate-limit.sqlite3"
os.environ["DOCOS_QUOTA_DB"] = "/tmp/docos-test-quotas.sqlite3"

for path in (os.environ["DOCOS_LICENSE_DB"], os.environ["DOCOS_ANALYTICS_DB"], os.environ["DOCOS_RATE_LIMIT_DB"], os.environ["DOCOS_QUOTA_DB"]):
    Path(path).unlink(missing_ok=True)

from pypdf import PdfWriter
from pypdf import PdfReader
from PIL import Image
from reportlab.pdfgen import canvas as rl_canvas

import app as docos

# Public hosts keep the daily limit and, outside the free offer, a Pro-only Batch.
on_a_limited_host = patch.dict(os.environ, {"DOCOS_FREE_LIMITS": "1", "DOCOS_BATCH_FREE_UNTIL": ""})


def make_pdf(pages=1):
    output = BytesIO()
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=144, height=144)
    writer.write(output)
    output.seek(0)
    return output


def make_encrypted_pdf(password="secret"):
    output = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=144, height=144)
    writer.encrypt(password)
    writer.write(output)
    output.seek(0)
    return output


def make_metadata_pdf():
    output = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=144, height=144)
    writer.add_metadata({"/Title": "Original title", "/Author": "Original author"})
    writer.write(output)
    output.seek(0)
    return output


def make_text_pdf():
    output = BytesIO()
    canvas = rl_canvas.Canvas(output, pagesize=(144, 144))
    canvas.drawString(20, 100, "DocOS extracts text")
    canvas.showPage()
    canvas.drawString(20, 100, "Second page content")
    canvas.save()
    output.seek(0)
    return output


def make_form_pdf():
    output = BytesIO()
    canvas = rl_canvas.Canvas(output, pagesize=(300, 200))
    canvas.drawString(24, 168, "Full name")
    canvas.acroForm.textfield(name="full_name", x=100, y=158, width=160, height=22, value="")
    canvas.drawString(24, 128, "Company")
    canvas.acroForm.textfield(name="company", x=100, y=118, width=160, height=22, value="")
    canvas.save()
    output.seek(0)
    return output


def make_image(width=100, height=60):
    output = BytesIO()
    image = Image.new("RGB", (width, height), "#2d6cdf")
    image.save(output, format="PNG")
    output.seek(0)
    return output


def zip_names(response):
    with zipfile.ZipFile(BytesIO(response.data)) as archive:
        return set(archive.namelist())


class DocOSAppTests(TestCase):
    def setUp(self):
        docos.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        self.client = docos.app.test_client()

    def activate_pro(self, email="customer@example.com"):
        license_key = docos._create_license(email=email)
        response = self.client.post(
            "/api/license/verify",
            json={"email": email, "license_key": license_key},
        )
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertTrue(payload["ok"])
        return payload["token"]

    def test_health_endpoint(self):
        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["service"], "docos")
        self.assertEqual(set(payload["engines"]), {"libreoffice", "ocr"})
        self.assertNotIn("revision", payload)

    def test_health_endpoint_reports_short_build_revision(self):
        with patch.dict(os.environ, {"RENDER_GIT_COMMIT": "abcdef1234567890"}):
            response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["revision"], "abcdef123456")

    def test_public_pages_show_core_product_copy(self):
        dashboard = self.client.get("/")
        setup = self.client.get("/setup")

        self.assertEqual(dashboard.status_code, 200)
        self.assertIn(b"DocOS", dashboard.data)
        self.assertIn(b"Find a tool", dashboard.data)
        self.assertIn(b'href="/setup"', dashboard.data)
        self.assertIn(b"theme-toggle.js", dashboard.data)
        self.assertIn(b"site-shell.js", dashboard.data)
        self.assertIn(b"docos-mark.svg", dashboard.data)
        self.assertIn(b"theme-init.js", dashboard.data)
        self.assertEqual(setup.status_code, 200)
        self.assertIn(b"Local engines", setup.data)
        self.assertIn(b"Production security", setup.data)
        self.assertIn(b"Commerce and licensing", setup.data)
        self.assertIn(b"Publish readiness", setup.data)
        self.assertIn(b"Preflight script", setup.data)
        self.assertIn(b"Publish script", setup.data)
        self.assertIn(b"Secret generator", setup.data)

    @on_a_limited_host
    def test_tool_navigation_api_uses_canonical_registry(self):
        response = self.client.get("/api/tools")

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertTrue(payload["ok"])
        tools = payload["tools"]
        compress = next(tool for tool in tools if tool["slug"] == "/compress-pdf")
        self.assertEqual(compress["name"], "Compress")
        self.assertEqual(compress["category"], "Convert")
        self.assertIn("/compress", compress["aliases"])
        self.assertTrue(any(tool["slug"] == "/pro" for tool in tools))
        self.assertTrue(any(tool["slug"] == "/setup" for tool in tools))

    def test_favicon_serves_docos_mark(self):
        response = self.client.get("/favicon.ico")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "image/vnd.microsoft.icon")
        self.assertTrue(response.data.startswith(b"\x00\x00\x01\x00"))
        response.close()

    def test_dashboard_head_links_browser_compatible_site_icons(self):
        response = self.client.get("/")
        html = response.get_data(as_text=True)
        head = html.split("</head>", 1)[0]

        self.assertIn('rel="icon" href="/static/favicon-32.png" type="image/png"', head)
        self.assertIn('rel="icon" href="/static/docos-mark.svg" type="image/svg+xml"', head)
        self.assertIn('rel="apple-touch-icon" href="/static/apple-touch-icon.png"', head)
        self.assertIn('rel="manifest" href="/static/manifest.webmanifest"', head)

    def test_setup_page_reports_production_readiness_items(self):
        env = {
            "DOCOS_STRIPE_SECRET_KEY": "sk_test_ready",
            "DOCOS_STRIPE_MONTHLY_PRICE_ID": "price_monthly_ready",
            "DOCOS_STRIPE_ANNUAL_PRICE_ID": "price_annual_ready",
            "DOCOS_STRIPE_PORTAL_ENABLED": "1",
            "DOCOS_PUBLIC_URL": "https://docos.example",
            "DOCOS_SUPPORT_EMAIL": "support@docos.example",
            "DOCOS_SERVER_QUOTAS_ENABLED": "1",
        }
        with patch.dict(os.environ, env, clear=False):
            response = self.client.get("/setup")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Stripe Checkout", response.data)
        self.assertIn(b"Annual price", response.data)
        self.assertIn(b"Stripe Billing Portal", response.data)
        self.assertIn(b"Support email", response.data)
        self.assertIn(b"Public URL", response.data)
        self.assertIn(b"Server export quotas", response.data)
        self.assertIn(b"Deployment readiness", response.data)

    def test_sample_pdfs_are_available_for_demo_flows(self):
        response = self.client.get("/samples/basic.pdf")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/pdf")
        reader = PdfReader(BytesIO(response.data))
        self.assertEqual(len(reader.pages), 2)

        form_response = self.client.get("/samples/form.pdf")
        self.assertEqual(form_response.status_code, 200)
        form_reader = PdfReader(BytesIO(form_response.data))
        fields = form_reader.get_fields()
        self.assertIn("sample_name", fields)
        self.assertIn("sample_company", fields)

    def test_analytics_csv_export_is_available_to_admin(self):
        os.environ["DOCOS_ANALYTICS_ENABLED"] = "1"
        try:
            docos._track_analytics("tool_success", "/compress-pdf", "Compress")
            response = self.client.get(
                "/analytics.csv",
                headers={"X-DocOS-Analytics-Token": "test-analytics-token"},
            )
        finally:
            os.environ["DOCOS_ANALYTICS_ENABLED"] = "0"

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "text/csv")
        self.assertIn(b"day,event,path,tool,count", response.data)
        self.assertIn(b"tool_success,/compress-pdf,Compress", response.data)

    def test_admin_uses_session_auth_and_csrf_instead_of_url_tokens(self):
        leaked = self.client.get("/admin/licenses?token=test-admin-token")
        login_page = self.client.get("/admin/login")
        csrf_match = re.search(rb'name="csrf_token" value="([^"]+)"', login_page.data)

        self.assertEqual(leaked.status_code, 404)
        self.assertEqual(login_page.status_code, 200)
        self.assertIsNotNone(csrf_match)

        login = self.client.post(
            "/admin/login",
            data={"admin_token": "test-admin-token", "csrf_token": csrf_match.group(1).decode("utf-8")},
        )
        self.assertEqual(login.status_code, 302)
        self.assertEqual(login.headers["Location"], "/admin/licenses")

        dashboard = self.client.get("/admin/licenses")
        self.assertEqual(dashboard.status_code, 200)
        self.assertNotIn(b"test-admin-token", dashboard.data)

        missing_csrf = self.client.post("/admin/licenses", data={"email": "buyer@example.com", "plan": "pro"})
        self.assertEqual(missing_csrf.status_code, 400)

        with self.client.session_transaction() as session_data:
            csrf_token = session_data["docos_csrf_token"]
        created = self.client.post(
            "/admin/licenses",
            data={"email": "buyer@example.com", "plan": "pro", "csrf_token": csrf_token},
        )
        self.assertEqual(created.status_code, 200)

        logout = self.client.post("/admin/logout", data={"csrf_token": csrf_token})
        self.assertEqual(logout.status_code, 302)
        self.assertEqual(self.client.get("/admin/licenses").status_code, 404)

    def test_security_policy_allows_local_pdf_previews(self):
        response = self.client.get("/compress-pdf")
        policy = response.headers["Content-Security-Policy"]

        self.assertIn("frame-src 'self' blob:", policy)
        self.assertIn("img-src 'self' data: blob:", policy)
        self.assertEqual(response.headers["Cross-Origin-Opener-Policy"], "same-origin")
        self.assertEqual(response.headers["Cross-Origin-Embedder-Policy"], "require-corp")
        self.assertEqual(response.headers["Cross-Origin-Resource-Policy"], "same-origin")
        self.assertIn(b'/static/theme-init.js?v=docos-theme-1', response.data)
        self.assertNotIn(b"<script>(function()", response.data)

    def test_plain_http_pages_do_not_send_their_files_to_https(self):
        # Safari upgrades even localhost, which left a self-hosted copy without styles or scripts.
        plain = self.client.get("/").headers["Content-Security-Policy"]
        secure = self.client.get("/", base_url="https://docos.example").headers["Content-Security-Policy"]
        with patch.dict(os.environ, {"DOCOS_FORCE_HSTS": "1"}, clear=False):
            forced = self.client.get("/").headers["Content-Security-Policy"]
        self.assertNotIn("upgrade-insecure-requests", plain)
        self.assertIn("upgrade-insecure-requests", secure)
        self.assertIn("upgrade-insecure-requests", forced)

    def test_export_limit_offers_pro_only_when_it_is_on_sale(self):
        Path(docos.QUOTA_DB_PATH).unlink(missing_ok=True)

        def extract():
            return self.client.post("/clean/build", data={"pdf": (make_pdf(), "a.pdf")}, content_type="multipart/form-data")

        with patch.object(docos, "FREE_EXPORTS_PER_DAY", 1), patch.dict(os.environ, {"DOCOS_SERVER_QUOTAS_ENABLED": "1"}, clear=False):
            os.environ.pop("DOCOS_PAYMENTS_ENABLED", None)
            self.assertEqual(extract().status_code, 200)
            refused = extract()
            page = self.client.get("/compress-pdf").get_data(as_text=True)
            os.environ["DOCOS_PAYMENTS_ENABLED"] = "1"
            on_sale = extract()
        self.assertEqual((refused.status_code, on_sale.status_code), (429, 429))
        self.assertIn("You can export again tomorrow.", refused.get_data(as_text=True))
        self.assertNotIn("Pro", refused.get_data(as_text=True))
        self.assertIn('data-daily-limit="1" data-payments="0"', page)
        self.assertIn("Upgrade to Pro", on_sale.get_data(as_text=True))

    def test_a_copy_people_run_themselves_has_no_limits_and_an_open_batch(self):
        def batch():
            files = [(make_pdf(), "one.pdf"), (make_pdf(), "two.pdf")]
            return self.client.post("/batch/compress", data={"pdfs": files, "mode": "standard"}, content_type="multipart/form-data")

        with patch.dict(os.environ, {}, clear=False):
            for name in ("DOCOS_FREE_LIMITS", "DOCOS_PAYMENTS_ENABLED", "DOCOS_SERVER_QUOTAS_ENABLED", "FLASK_ENV"):
                os.environ.pop(name, None)
            self.assertFalse(docos._free_limits_enabled())
            page = self.client.get("/batch").get_data(as_text=True)
            tools = {tool["slug"]: tool for tool in self.client.get("/api/tools").get_json()["tools"]}
            for isolated in ("0", "1"):
                with patch.dict(os.environ, {"DOCOS_ISOLATE_PROCESSING": isolated}, clear=False):
                    response = batch()
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.mimetype, "application/zip")
            self.assertNotIn("data-pro-gate", page)
            self.assertIn('data-limits="0"', page)
            self.assertFalse(tools["/batch"]["pro_required"])
            self.assertNotIn("/pro", tools)
            self.assertNotIn("/pro<", self.client.get("/sitemap.xml").get_data(as_text=True))
            self.assertEqual(self.client.get("/pro").headers["Location"], "/batch")

        # A public host, a host with quotas, and a host that sells Pro keep the limits.
        for setting in ({"FLASK_ENV": "production"}, {"RENDER": "true"}, {"DOCOS_SERVER_QUOTAS_ENABLED": "1"},
                        {"DOCOS_FREE_LIMITS": "0", "DOCOS_PAYMENTS_ENABLED": "1"}):
            with self.subTest(setting=setting), patch.dict(os.environ, setting, clear=False):
                self.assertTrue(docos._free_limits_enabled())
        with patch.dict(os.environ, {"FLASK_ENV": "production", "DOCOS_FREE_LIMITS": "0"}, clear=False):
            self.assertFalse(docos._free_limits_enabled())
        with on_a_limited_host:
            self.assertIn("data-pro-gate", self.client.get("/batch").get_data(as_text=True))
            self.assertIn(b"Activate DocOS Pro", batch().data)

    def forget_requests(self):
        """Tests in this file share one minute of the rate limit, so a test that sends many requests must not use it up."""
        docos._ensure_rate_limit_db()
        with docos._sqlite_connection(docos.RATE_LIMIT_DB_PATH) as connection:
            connection.execute("DELETE FROM rate_limits")

    def run_batches(self):
        """Run every uploaded batch workflow that needs no extra engine, without Pro."""
        extra = {
            "compress": {"mode": "standard"},
            "stamp": {"stamp_type": "text", "stamp_text": "DRAFT"},
            "convert": {"conversion": "pdf-to-jpg"},
            "organize": {"page_order": "all"},
            "lock": {"password": "secret-pass", "confirm_password": "secret-pass"},
        }
        return {
            name: self.client.post(
                f"/batch/{name}",
                data={"pdfs": [(make_pdf(), "one.pdf"), (make_pdf(), "two.pdf")], **fields},
                content_type="multipart/form-data",
            )
            for name, fields in extra.items()
        }

    def test_batch_offer_opens_batch_through_its_last_day_then_hides_it(self):
        self.forget_requests()
        self.addCleanup(self.forget_requests)
        def on(day, **settings):
            clock = patch.object(docos, "date", wraps=date, **{"today.return_value": day})
            return clock, patch.dict(os.environ, {"DOCOS_FREE_LIMITS": "1", "DOCOS_BATCH_FREE_UNTIL": "2030-06-15", **settings})

        def surfaces():
            tools = {tool["slug"]: tool for tool in self.client.get("/api/tools").get_json()["tools"]}
            return (
                tools.get("/batch"),
                "/batch<" in self.client.get("/sitemap.xml").get_data(as_text=True),
                'href="/batch"' in self.client.get("/").get_data(as_text=True),
                'data-batch="1"' in self.client.get("/").get_data(as_text=True),
            )

        for isolated in ("0", "1"):
            clock, settings = on(date(2030, 6, 15), DOCOS_ISOLATE_PROCESSING=isolated)
            with clock, settings:
                page = self.client.get("/batch").get_data(as_text=True)
                self.assertIn("Available for a limited time", page)
                self.assertIn("until 15 June 2030", page)
                self.assertNotIn("data-pro-gate", page)
                self.assertNotIn('id="watch-folder"', page)
                self.assertIn('data-limits="1"', page)  # The daily export limit stays.
                self.assertIn("Until 15 June 2030", self.client.get("/pro").get_data(as_text=True))
                tool, *shown = surfaces()
                self.assertFalse(tool["pro_required"])
                self.assertEqual(shown, [True, True, True])
                for name, response in self.run_batches().items():
                    with self.subTest(workflow=name, isolated=isolated):
                        self.assertEqual(response.status_code, 200)
                        names = zip_names(response)
                        self.assertEqual(len(names), 3)
                        self.assertIn("docos-batch-report.csv", names)

        # The day after, with an unreadable or empty date, or with Pro on sale, Batch needs Pro again.
        closed = [on(date(2030, 6, 16)), on(date(2030, 6, 1), DOCOS_BATCH_FREE_UNTIL="soon"), on(date(2030, 6, 1), DOCOS_BATCH_FREE_UNTIL="")]
        for clock, settings in closed:
            with clock, settings:
                self.assertEqual(surfaces(), (None, False, False, False))
                page = self.client.get("/batch").get_data(as_text=True)
                self.assertNotIn("limited time", page)
                self.assertIn("data-pro-gate", page)
                for response in self.run_batches().values():
                    self.assertEqual(response.status_code, 400)
                    self.assertIn(b"Activate DocOS Pro", response.data)
        clock, settings = on(date(2030, 6, 1), DOCOS_PAYMENTS_ENABLED="1")
        with clock, settings:
            tool, *shown = surfaces()
            self.assertTrue(tool["pro_required"])
            self.assertEqual(shown, [True, True, True])
            self.assertEqual(self.run_batches()["compress"].status_code, 400)

    def test_a_failed_batch_during_the_offer_shows_the_same_offer_and_limits(self):
        settings = {"DOCOS_FREE_LIMITS": "1", "DOCOS_SERVER_QUOTAS_ENABLED": "0", "DOCOS_BATCH_FREE_UNTIL": "9999-12-31"}
        for isolated in ("0", "1"):
            with self.subTest(isolated=isolated), patch.dict(os.environ, {**settings, "DOCOS_ISOLATE_PROCESSING": isolated}):
                response = self.client.post(
                    "/batch/lock",
                    data={"pdfs": [(make_pdf(), "one.pdf")], "password": "first-pass", "confirm_password": "other-pass"},
                    content_type="multipart/form-data",
                )
                page = response.get_data(as_text=True)
                self.assertEqual(response.status_code, 400)
                self.assertIn('role="alert"', page)
                self.assertIn("until 31 December 9999", page)
                self.assertIn('data-limits="1"', page)
                self.assertNotIn("data-pro-gate", page)
                self.assertNotIn('id="watch-folder"', page)

    def test_batch_offer_keeps_the_daily_quota_and_watch_folder_limits(self):
        self.forget_requests()
        self.addCleanup(self.forget_requests)
        settings = {"DOCOS_FREE_LIMITS": "1", "DOCOS_SERVER_QUOTAS_ENABLED": "1", "DOCOS_BATCH_FREE_UNTIL": "9999-12-31",
                    "DOCOS_ENABLE_WATCH_FOLDER": "1"}
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, settings), \
                patch.object(docos, "QUOTA_DB_PATH", Path(folder) / "quotas.sqlite3"), \
                patch.object(docos, "_quota_db_ready", False), patch.object(docos, "FREE_EXPORTS_PER_DAY", 2):
            codes = [response.status_code for response in self.run_batches().values()]
            self.assertEqual(codes, [200, 200, 429, 429, 429])
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {**settings, "DOCOS_SERVER_QUOTAS_ENABLED": "0"}):
            page = self.client.get("/batch").get_data(as_text=True)
            self.assertEqual(page.count("data-pro-gate"), 1)
            response = self.client.post("/batch/watch-folder", data={"source_folder": folder, "output_folder": folder})
            self.assertEqual(response.status_code, 400)
            self.assertIn(b"Activate DocOS Pro", response.data)

    def test_browser_posts_reject_cross_site_requests_but_allow_same_origin(self):
        rejected = self.client.post(
            "/pdf/preview-pages",
            headers={"Sec-Fetch-Site": "cross-site", "Origin": "https://attacker.invalid"},
            data={"pdf": (make_pdf(), "sample.pdf")},
            content_type="multipart/form-data",
        )
        allowed = self.client.post(
            "/pdf/preview-pages",
            headers={"Sec-Fetch-Site": "same-origin", "Origin": "http://localhost"},
            data={"pdf": (make_pdf(), "sample.pdf")},
            content_type="multipart/form-data",
        )

        self.assertEqual(rejected.status_code, 403)
        self.assertEqual(allowed.status_code, 200)

    def test_webhooks_allow_server_requests_without_browser_origin_headers(self):
        with patch.object(docos, "_verify_stripe_signature", return_value=False):
            response = self.client.post("/api/webhooks/stripe", json={})
        self.assertEqual(response.status_code, 400)

    @on_a_limited_host
    def test_pro_forms_do_not_fallback_to_sensitive_get_queries(self):
        response = self.client.get("/pro")
        html = response.get_data(as_text=True)

        self.assertNotRegex(html, r"<form[^>]*class=\"pro-activation[^\"]*\"(?![^>]*method=\"post\")")
        self.assertNotIn('method="get"', html)

    @on_a_limited_host
    def test_prices_and_checkout_stay_hidden_until_payments_are_enabled(self):
        # Stripe settings alone must not put Pro on sale.
        stripe = {
            "DOCOS_STRIPE_SECRET_KEY": "sk_test_123",
            "DOCOS_STRIPE_MONTHLY_PRICE_ID": "price_monthly_123",
            "DOCOS_PUBLIC_URL": "https://docos.example",
        }
        with patch.dict(os.environ, stripe, clear=False), patch("app.url_request.urlopen") as stripe_api:
            os.environ.pop("DOCOS_PAYMENTS_ENABLED", None)
            hidden = self.client.get("/pro").get_data(as_text=True)
            refused = self.client.post("/api/checkout/start", json={"plan": "monthly"})
        for text in ("$9", "$90", "Start secure checkout", "data-checkout-form", "Pro monthly"):
            self.assertNotIn(text, hidden)
        self.assertIn("data-pro-activation", hidden)
        self.assertIn("data-license-recovery", hidden)
        self.assertEqual(refused.status_code, 404)
        stripe_api.assert_not_called()

        with patch.dict(os.environ, {"DOCOS_PAYMENTS_ENABLED": "1"}, clear=False):
            shown = self.client.get("/pro").get_data(as_text=True)
        self.assertIn("$9/month", shown)
        self.assertIn("Start secure checkout", shown)

    def test_recovery_and_checkout_secrets_use_url_fragments(self):
        with self.client.application.test_request_context("/"):
            with patch.dict(os.environ, {"DOCOS_PUBLIC_URL": "https://docos.example"}, clear=False):
                recovery_url = docos._recovery_activation_url("signed-secret")
                self.assertEqual(recovery_url, "https://docos.example/pro#recovery_token=signed-secret")

        with patch.dict(
            os.environ,
            {
                "DOCOS_STRIPE_SECRET_KEY": "sk_test",
                "DOCOS_STRIPE_MONTHLY_PRICE_ID": "price_monthly",
                "DOCOS_PUBLIC_URL": "https://docos.example",
            },
            clear=False,
        ):
            with patch("app.url_request.urlopen") as urlopen:
                urlopen.return_value.__enter__.return_value.read.return_value = b'{"url":"https://checkout.stripe.test/session"}'
                docos._stripe_checkout_session("monthly")
                payload = urlopen.call_args.args[0].data.decode("utf-8")
        self.assertIn("success_url=https%3A%2F%2Fdocos.example%2Fpro%23checkout%3Dsuccess", payload)
        self.assertIn("cancel_url=https%3A%2F%2Fdocos.example%2Fpro%23checkout%3Dcancelled", payload)

    def test_recovery_links_fail_closed_without_a_production_public_url(self):
        with self.client.application.test_request_context("/", base_url="https://attacker.invalid"):
            with patch.dict(os.environ, {"RENDER": "true"}, clear=False):
                with patch.object(docos, "_configured_public_url", return_value=""):
                    with self.assertRaisesRegex(ValueError, "DOCOS_PUBLIC_URL"):
                        docos._recovery_activation_url("signed-secret")

    def test_isolated_processor_environment_excludes_application_secrets(self):
        with patch.dict(
            os.environ,
            {
                "DOCOS_STRIPE_SECRET_KEY": "stripe-secret",
                "DOCOS_SMTP_PASSWORD": "mail-secret",
                "DOCOS_ADMIN_TOKEN": "admin-secret",
                "DOCOS_LICENSE_DB": "/private/licenses.sqlite3",
                "DOCOS_MAX_PDF_PAGES": "250",
            },
            clear=False,
        ):
            environment = docos._processor_environment("/tmp/isolated-job")

        self.assertNotIn("DOCOS_STRIPE_SECRET_KEY", environment)
        self.assertNotIn("DOCOS_SMTP_PASSWORD", environment)
        self.assertNotIn("DOCOS_ADMIN_TOKEN", environment)
        self.assertNotEqual(environment["DOCOS_LICENSE_DB"], "/private/licenses.sqlite3")
        self.assertEqual(environment["DOCOS_MAX_PDF_PAGES"], "250")
        self.assertEqual(environment["DOCOS_PROCESSOR_CHILD"], "1")

    def test_isolated_processor_can_complete_a_pdf_export(self):
        with patch.dict(os.environ, {"DOCOS_ISOLATE_PROCESSING": "1"}, clear=False):
            response = self.client.post(
                "/compress/build",
                data={"pdf": (make_pdf(), "isolated.pdf"), "mode": "standard"},
                content_type="multipart/form-data",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/pdf")
        self.assertEqual(response.headers["X-DocOS-Processor-Isolation"], "process")
        self.assertEqual(len(PdfReader(BytesIO(response.data)).pages), 1)

    @on_a_limited_host
    def test_isolated_processor_requires_parent_pro_entitlement(self):
        with patch.dict(os.environ, {"DOCOS_ISOLATE_PROCESSING": "1"}, clear=False):
            response = self.client.post(
                "/batch/compress",
                data={"pdfs": [(make_pdf(), "one.pdf")], "mode": "standard"},
                content_type="multipart/form-data",
            )
        self.assertEqual(response.status_code, 400)
        self.assertIn(b"Activate DocOS Pro", response.data)

    def test_isolated_processor_failure_is_generic_and_fail_closed(self):
        with patch.dict(os.environ, {"DOCOS_ISOLATE_PROCESSING": "1"}, clear=False):
            with patch.object(docos, "_run_isolated_processor", side_effect=TimeoutError("internal detail")):
                response = self.client.post(
                    "/compress/build",
                    data={"pdf": (make_pdf(), "timeout.pdf"), "mode": "standard"},
                    content_type="multipart/form-data",
                )
        self.assertEqual(response.status_code, 503)
        self.assertNotIn(b"internal detail", response.data)
        self.assertIn(b"stopped safely", response.data)

    def test_production_runtime_uses_bounded_sync_workers(self):
        config = (Path(__file__).resolve().parents[1] / "gunicorn.conf.py").read_text(encoding="utf-8")
        dockerfile = (Path(__file__).resolve().parents[1] / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("class PromptSyncWorker(SyncWorker)", config)
        self.assertIn("worker_class = PromptSyncWorker", config)
        self.assertIn("threads = 1", config)
        self.assertIn("max_requests", config)
        self.assertIn("RLIMIT_AS", config)
        self.assertIn('CMD ["gunicorn", "--config", "gunicorn.conf.py", "app:app"]', dockerfile)

    def test_shared_rate_limit_blocks_requests_across_clients(self):
        docos._ensure_rate_limit_db()
        with docos._sqlite_connection(docos.RATE_LIMIT_DB_PATH) as connection:
            connection.execute("DELETE FROM rate_limits")
        try:
            with patch.object(docos, "RATE_LIMIT_REQUESTS", 1):
                first = docos.app.test_client().get("/privacy")
                second = docos.app.test_client().get("/terms")
            self.assertEqual(first.status_code, 200)
            self.assertEqual(second.status_code, 429)
        finally:
            with docos._sqlite_connection(docos.RATE_LIMIT_DB_PATH) as connection:
                connection.execute("DELETE FROM rate_limits")

    def test_admin_login_has_a_stricter_shared_rate_limit(self):
        docos._ensure_rate_limit_db()
        with docos._sqlite_connection(docos.RATE_LIMIT_DB_PATH) as connection:
            connection.execute("DELETE FROM rate_limits")
        client = docos.app.test_client()
        login_page = client.get("/admin/login")
        csrf = re.search(rb'name="csrf_token" value="([^"]+)"', login_page.data).group(1).decode("utf-8")
        try:
            with patch.object(docos, "AUTH_RATE_LIMIT_REQUESTS", 2):
                first = client.post("/admin/login", data={"admin_token": "wrong", "csrf_token": csrf})
                second = client.post("/admin/login", data={"admin_token": "wrong", "csrf_token": csrf})
                blocked = client.post("/admin/login", data={"admin_token": "wrong", "csrf_token": csrf})
            self.assertEqual(first.status_code, 401)
            self.assertEqual(second.status_code, 401)
            self.assertEqual(blocked.status_code, 429)
        finally:
            with docos._sqlite_connection(docos.RATE_LIMIT_DB_PATH) as connection:
                connection.execute("DELETE FROM rate_limits")

    def test_render_environment_is_treated_as_production(self):
        with patch.dict(os.environ, {"RENDER": "true"}, clear=False):
            self.assertTrue(docos._is_production())

    def test_shared_preview_endpoint_returns_page_images(self):
        response = self.client.post(
            "/pdf/preview-pages",
            data={"pdf": (make_text_pdf(), "sample.pdf"), "scale": "0.8"},
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertTrue(payload["ok"])
        self.assertEqual(len(payload["pages"]), 2)
        self.assertTrue(payload["pages"][0]["image"].startswith("data:image/jpeg;base64,"))

    def test_shared_preview_endpoint_handles_encrypted_and_damaged_pdfs(self):
        locked = self.client.post(
            "/pdf/preview-pages",
            data={"pdf": (make_encrypted_pdf(), "locked.pdf")},
            content_type="multipart/form-data",
        )
        unlocked = self.client.post(
            "/pdf/preview-pages",
            data={"pdf": (make_encrypted_pdf(), "locked.pdf"), "password": "secret"},
            content_type="multipart/form-data",
        )
        damaged = self.client.post(
            "/pdf/preview-pages",
            data={"pdf": (BytesIO(b"not a real pdf"), "damaged.pdf")},
            content_type="multipart/form-data",
        )

        self.assertEqual(locked.status_code, 400)
        self.assertIn("password", locked.get_json()["error"].lower())
        self.assertEqual(unlocked.status_code, 200)
        self.assertTrue(unlocked.get_json()["pages"][0]["image"].startswith("data:image/jpeg;base64,"))
        self.assertEqual(damaged.status_code, 400)
        self.assertIn("valid pdf", damaged.get_json()["error"].lower())

    def test_preview_rejects_pdf_above_page_limit(self):
        with patch.object(docos, "MAX_PDF_PAGES", 1, create=True):
            response = self.client.post(
                "/pdf/preview-pages",
                data={"pdf": (make_pdf(2), "too-many-pages.pdf")},
                content_type="multipart/form-data",
            )

        self.assertEqual(response.status_code, 400)
        self.assertIn("supports up to 1 pages", response.get_json()["error"])

    def test_batch_target_size_controls_are_unit_aware(self):
        response = self.client.get("/batch")

        self.assertEqual(response.status_code, 200)
        self.assertGreaterEqual(response.data.count(b"data-target-size-group"), 2)
        self.assertGreaterEqual(response.data.count(b'min="0.04"'), 2)
        self.assertIn(b"compress-tool.js", response.data)

    def test_public_legal_pages_are_available(self):
        for path, text in (
            ("/privacy", b"Privacy"),
            ("/terms", b"Terms"),
            ("/refunds", b"Refund"),
            ("/contact", b"Contact"),
        ):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, path)
            self.assertIn(text, response.data, path)
            self.assertEqual(response.data.count(b"site-shell.js"), 1, path)
            self.assertIn(b'rel="canonical"', response.data, path)

    def test_pages_link_to_the_source_code(self):
        default = "https://github.com/bugwishperer18/docos"
        for configured, expected in (
            ("", default),
            ("https://git.example/changed-docos", "https://git.example/changed-docos"),
            ("javascript:alert(1)", default),
            ('https://git.example/"><script>', "https://git.example/&#34;&gt;&lt;script&gt;"),
        ):
            with self.subTest(configured=configured), patch.dict(os.environ, {"DOCOS_SOURCE_URL": configured}):
                self.assertIn(f'data-source-url="{expected}"', self.client.get("/").get_data(as_text=True))
                self.assertIn(f'href="{expected}"', self.client.get("/terms").get_data(as_text=True))

    def test_seo_sections_render_for_canonical_tool_pages(self):
        response = self.client.get("/compress-pdf")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Workflow", response.data)
        self.assertIn(b"File handling", response.data)
        self.assertIn(b"What to expect", response.data)
        self.assertIn(b"Before sharing", response.data)

    def test_canonical_tool_routes_return_success(self):
        for path in docos.SITEMAP_PATHS:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertLess(response.status_code, 400)

    def test_tool_registry_drives_public_metadata(self):
        required_fields = {
            "name",
            "slug",
            "aliases",
            "category",
            "description",
            "seo_title",
            "seo_description",
            "pro_required",
            "status",
            "smoke_text",
        }
        allowed_categories = {"Organize", "Convert", "Protect", "Sign", "Extract", "Pro"}
        self.assertGreaterEqual(len(docos.TOOL_REGISTRY), 20)
        self.assertEqual(len(docos.TOOL_REGISTRY_BY_SLUG), len(docos.TOOL_REGISTRY))
        for tool in docos.TOOL_REGISTRY:
            with self.subTest(tool=tool["name"]):
                self.assertTrue(required_fields.issubset(tool))
                self.assertIn(tool["category"], allowed_categories)
                self.assertIn(tool["slug"], docos.SITEMAP_PATHS)
                self.assertIn(tool["slug"], docos.SEO_PAGES)
                self.assertEqual(docos.SEO_PAGES[tool["slug"]][0], tool["seo_title"])
                for alias in tool["aliases"]:
                    self.assertEqual(docos.SEO_CANONICALS.get(alias), tool["slug"])

    def test_pdf_to_jpg_conversion_returns_zip(self):
        response = self.client.post(
            "/convert/pdf-to-jpg",
            data={
                "pdf": (make_pdf(), "sample.pdf"),
                "scale": "1",
                "quality": "80",
            },
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/zip")
        self.assertIn("page-1.jpg", zip_names(response))

    def test_orderly_builds_a_bundle_with_contents_and_headers(self):
        response = self.client.post(
            "/orderly/build",
            data={
                "pdfs": [(make_text_pdf(), "first.pdf"), (make_text_pdf(), "second.pdf")],
                "order[]": ["second.pdf", "first.pdf"],
                "header[]": ["Alpha", "Beta"],
                "toc": "on",
            },
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 200)
        pages = [page.extract_text() for page in PdfReader(BytesIO(response.data)).pages]
        self.assertEqual(len(pages), 5)
        self.assertIn("Table of Contents", pages[0])
        self.assertIn("Alpha (Page 1 of 2)", pages[1])
        self.assertIn("DocOS extracts text", pages[1])
        self.assertIn("Beta (Page 2 of 2)", pages[4])

    def test_rotate_pdf_returns_pdf(self):
        response = self.client.post(
            "/rotate/build",
            data={
                "pdf": (make_pdf(2), "sample.pdf"),
                "pages": "2",
                "degrees": "90",
            },
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/pdf")
        self.assertEqual(response.headers["X-DocOS-Pages"], "1/2")

    def test_crop_pdf_updates_cropbox(self):
        response = self.client.post(
            "/crop-pdf/build",
            data={
                "pdf": (make_pdf(2), "sample.pdf"),
                "pages": "1",
                "margin": "12",
                "output_filename": "sample cropped",
            },
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/pdf")
        self.assertEqual(response.headers["X-DocOS-Pages"], "1/2")
        self.assertIn("sample cropped.pdf", response.headers["Content-Disposition"])
        reader = PdfReader(BytesIO(response.data))
        first_box = reader.pages[0].cropbox
        second_box = reader.pages[1].cropbox
        self.assertEqual(float(first_box.left), 12)
        self.assertEqual(float(first_box.bottom), 12)
        self.assertEqual(float(first_box.width), 120)
        self.assertEqual(float(second_box.width), 144)

    def test_press_can_crop_and_rotate_images(self):
        response = self.client.post(
            "/press/build",
            data={
                "images": (make_image(), "photo.png"),
                "rotate_degrees": "90",
                "crop_mode": "square",
                "target_size": "1",
                "target_unit": "MB",
            },
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/pdf")
        reader = PdfReader(BytesIO(response.data))
        self.assertEqual(len(reader.pages), 1)
        box = reader.pages[0].mediabox
        self.assertAlmostEqual(float(box.width), float(box.height), delta=1)

    def test_press_rejects_images_that_exceed_the_decoded_pixel_limit(self):
        with patch.object(Image, "MAX_IMAGE_PIXELS", 100):
            response = self.client.post(
                "/press/build",
                data={
                    "images": (make_image(21, 21), "oversized-pixels.png"),
                    "target_size": "1",
                    "target_unit": "MB",
                },
                content_type="multipart/form-data",
            )

        self.assertEqual(response.status_code, 400)
        self.assertIn(b"Could not read oversized-pixels.png as an image", response.data)

    def test_output_filename_preserves_safe_spaces(self):
        response = self.client.post(
            "/compress/build",
            data={
                "pdf": (make_pdf(), "Certificate Nepal.pdf"),
                "mode": "standard",
                "output_filename": "Certificate Nepal compressed",
            },
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/pdf")
        self.assertIn(
            "Certificate Nepal compressed.pdf",
            response.headers["Content-Disposition"],
        )

    def test_compress_target_size_accepts_mb_values_below_40(self):
        page = self.client.get("/compress-pdf")

        self.assertEqual(page.status_code, 200)
        self.assertIn(b'name="target_size" type="number" min="0.04"', page.data)
        self.assertIn(b"compress-tool.js", page.data)

        response = self.client.post(
            "/compress/build",
            data={
                "pdf": (make_pdf(), "large.pdf"),
                "mode": "balanced",
                "target_size": "8",
                "target_unit": "MB",
            },
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/pdf")

    def test_compress_returns_immediately_when_source_meets_target(self):
        source = make_pdf().getvalue()

        with patch("app.PdfReader") as reader, patch("app._optimize_pdf_streams", return_value=source) as optimize, patch(
            "app._rasterized_pdf_bytes"
        ) as rasterize:
            reader.return_value.is_encrypted = False
            result = docos._compress_pdf_bytes(source, "balanced", len(source) + 1)

        self.assertEqual(result, source)
        reader.assert_called_once()
        optimize.assert_not_called()
        rasterize.assert_not_called()

    def test_compress_fast_path_still_rejects_encrypted_pdf(self):
        source = make_encrypted_pdf().getvalue()

        with self.assertRaisesRegex(ValueError, "Unlock this PDF"):
            docos._compress_pdf_bytes(source, "balanced", len(source) + 1)

    def test_large_target_compression_avoids_repeated_full_raster_passes(self):
        source = make_pdf().getvalue()
        target = max(1, len(source) // 10)
        candidate = b"x" * (target + 1)

        with patch.object(docos, "LARGE_COMPRESSION_BYTES", 1, create=True), patch(
            "app._optimize_pdf_streams", return_value=source
        ) as optimize, patch("app._rasterized_pdf_bytes", return_value=candidate) as rasterize:
            result = docos._compress_pdf_bytes(source, "balanced", target)

        self.assertEqual(result, candidate)
        optimize.assert_not_called()
        rasterize.assert_called_once()

    def test_page_heavy_target_compression_skips_stream_rewrite(self):
        source = make_pdf().getvalue()
        target = max(1, len(source) // 10)
        candidate = b"x" * (target + 1)

        with patch.object(docos, "LARGE_COMPRESSION_BYTES", len(source) + 1), patch.object(
            docos, "LARGE_COMPRESSION_PAGES", 1, create=True
        ), patch("app._optimize_pdf_streams", return_value=source) as optimize, patch(
            "app._rasterized_pdf_bytes", return_value=candidate
        ):
            docos._compress_pdf_bytes(source, "balanced", target)

        optimize.assert_not_called()

    def test_balanced_compression_without_target_uses_one_raster_pass(self):
        source = make_pdf().getvalue()
        candidate = source[: max(1, len(source) // 2)]

        with patch("app._optimize_pdf_streams", return_value=source), patch(
            "app._rasterized_pdf_bytes", return_value=candidate
        ) as rasterize:
            result = docos._compress_pdf_bytes(source, "balanced")

        self.assertEqual(result, candidate)
        rasterize.assert_called_once()

    def test_metadata_tool_inspects_and_updates_pdf(self):
        inspect = self.client.post(
            "/metadata/inspect",
            data={"pdf": (make_metadata_pdf(), "sample.pdf")},
            content_type="multipart/form-data",
        )

        self.assertEqual(inspect.status_code, 200)
        payload = inspect.get_json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["metadata"]["title"], "Original title")
        self.assertEqual(payload["metadata"]["author"], "Original author")

        response = self.client.post(
            "/metadata/build",
            data={
                "pdf": (make_metadata_pdf(), "sample.pdf"),
                "title": "Updated title",
                "author": "DocOS",
                "subject": "Private document workflow",
                "keywords": "pdf, metadata",
                "clear_empty": "on",
            },
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/pdf")
        reader = PdfReader(BytesIO(response.data))
        self.assertEqual(reader.metadata["/Title"], "Updated title")
        self.assertEqual(reader.metadata["/Author"], "DocOS")
        self.assertEqual(reader.metadata["/Subject"], "Private document workflow")
        self.assertEqual(reader.metadata["/Keywords"], "pdf, metadata")

    def test_number_pdf_returns_numbered_copy(self):
        response = self.client.post(
            "/page-numbers/build",
            data={
                "pdf": (make_pdf(2), "sample.pdf"),
                "placement": "bottom-center",
                "start_number": "1",
                "font_size": "11",
                "opacity": "0.9",
                "margin": "24",
                "prefix": "Page ",
                "include_total": "on",
                "output_filename": "sample numbered",
            },
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/pdf")
        self.assertEqual(response.headers["X-DocOS-Pages"], "2")
        self.assertIn("sample numbered.pdf", response.headers["Content-Disposition"])
        reader = PdfReader(BytesIO(response.data))
        self.assertEqual(len(reader.pages), 2)

    def test_clean_pdf_removes_metadata(self):
        response = self.client.post(
            "/clean-pdf/build",
            data={
                "pdf": (make_metadata_pdf(), "private.pdf"),
                "output_filename": "private cleaned",
            },
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/pdf")
        self.assertEqual(response.headers["X-DocOS-Pages"], "1")
        self.assertIn("private cleaned.pdf", response.headers["Content-Disposition"])
        reader = PdfReader(BytesIO(response.data))
        self.assertNotEqual(reader.metadata.get("/Title"), "Original title")
        self.assertNotEqual(reader.metadata.get("/Author"), "Original author")

    def test_pdf_to_text_extracts_selectable_text(self):
        response = self.client.post(
            "/pdf-to-text/build",
            data={
                "pdf": (make_text_pdf(), "source.pdf"),
                "include_page_headers": "on",
                "output_filename": "source text",
            },
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "text/plain")
        self.assertEqual(response.headers["X-DocOS-Pages"], "2")
        self.assertEqual(response.headers["X-DocOS-Pages-With-Text"], "2")
        self.assertIn("source text.txt", response.headers["Content-Disposition"])
        self.assertIn(b"DocOS extracts text", response.data)
        self.assertIn(b"Second page content", response.data)

    def test_forms_inspects_and_fills_pdf_fields(self):
        inspect = self.client.post(
            "/fill-pdf/inspect",
            data={"pdf": (make_form_pdf(), "application.pdf")},
            content_type="multipart/form-data",
        )

        self.assertEqual(inspect.status_code, 200)
        payload = inspect.get_json()
        self.assertTrue(payload["ok"])
        field_names = {field["name"] for field in payload["fields"]}
        self.assertEqual(field_names, {"full_name", "company"})

        response = self.client.post(
            "/fill-pdf/build",
            data={
                "pdf": (make_form_pdf(), "application.pdf"),
                "field_values": json.dumps({"full_name": "Sudeep Baral", "company": "DocOS"}),
                "output_filename": "application filled",
            },
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/pdf")
        self.assertEqual(response.headers["X-DocOS-Fields-Filled"], "2")
        self.assertIn("application filled.pdf", response.headers["Content-Disposition"])
        reader = PdfReader(BytesIO(response.data))
        fields = reader.get_fields()
        self.assertEqual(fields["full_name"]["/V"], "Sudeep Baral")
        self.assertEqual(fields["company"]["/V"], "DocOS")

    @on_a_limited_host
    def test_tools_without_their_engine_are_not_offered(self):
        def pages(engine):
            with patch.object(docos, "_ocrmypdf_path", return_value=engine), patch.object(docos, "_soffice_path", return_value=engine):
                return {
                    path: self.client.get(path).get_data(as_text=True)
                    for path in ("/", "/api/tools", "/sitemap.xml", "/batch", "/pdf-converter", "/pro")
                }

        offers = {
            "/": ['href="/ocr-pdf"', "PowerPoint"],
            "/api/tools": ['"/ocr-pdf"', "PowerPoint decks"],
            "/sitemap.xml": ["/ocr-pdf<"],
            "/batch": ["#batch-ocr", 'id="batch-ocr"', "OCR language", 'value="ocr"', "Watch Folder OCR"],
            "/pdf-converter": ["Word to PDF", "PowerPoint to PDF", "LibreOffice", "OCRmyPDF"],
            "/pro": ["Lock, and OCR", "Does Convert support Word and PowerPoint?"],
        }
        missing, installed = pages(None), pages("/usr/bin/engine")
        for path, texts in offers.items():
            for text in texts:
                with self.subTest(path=path, text=text):
                    self.assertNotIn(text, missing[path])
                    self.assertIn(text, installed[path])
        self.assertIn("PDF to Word", missing["/pdf-converter"])
        self.assertIn('id="watch-folder"', missing["/batch"])

    def test_ocr_page_blocks_when_engine_unavailable(self):
        page = self.client.get("/ocr-pdf")
        self.assertEqual(page.status_code, 200)
        if not docos._ocrmypdf_path():
            self.assertIn(b"OCR is not installed", page.data)
            response = self.client.post(
                "/ocr-pdf/build",
                data={"pdf": (make_pdf(), "scan.pdf")},
                content_type="multipart/form-data",
            )
            self.assertEqual(response.status_code, 400)
            self.assertIn(b"OCRmyPDF and Tesseract", response.data)

    def test_flatten_pdf_returns_rasterized_pdf(self):
        response = self.client.post(
            "/flatten-pdf/build",
            data={
                "pdf": (make_text_pdf(), "source.pdf"),
                "scale": "1",
                "quality": "80",
                "output_filename": "source flattened",
            },
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/pdf")
        self.assertIn("source flattened.pdf", response.headers["Content-Disposition"])
        reader = PdfReader(BytesIO(response.data))
        self.assertEqual(len(reader.pages), 2)

    def test_redact_pdf_returns_rasterized_pdf(self):
        response = self.client.post(
            "/redact-pdf/build",
            data={
                "pdf": (make_text_pdf(), "source.pdf"),
                "redactions": json.dumps([{"page": 1, "x": 5, "y": 5, "width": 30, "height": 20}]),
                "scale": "1",
                "quality": "80",
                "output_filename": "source redacted",
            },
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/pdf")
        self.assertEqual(response.headers["X-DocOS-Redactions"], "1")
        self.assertIn("source redacted.pdf", response.headers["Content-Disposition"])
        reader = PdfReader(BytesIO(response.data))
        self.assertEqual(len(reader.pages), 2)

    def test_sign_and_stamp_accept_visual_overlay_coordinates(self):
        sign_response = self.client.post(
            "/sign/build",
            data={
                "pdf": (make_pdf(), "contract.pdf"),
                "signature_mode": "type",
                "typed_signature": "Sudeep Baral",
                "page_number": "1",
                "x_pct": "25",
                "y_pct": "35",
                "width_pct": "30",
                "output_filename": "contract signed",
            },
            content_type="multipart/form-data",
        )
        stamp_response = self.client.post(
            "/stamp/build",
            data={
                "pdf": (make_pdf(), "memo.pdf"),
                "stamp_type": "text",
                "stamp_text": "Approved",
                "page_number": "1",
                "x_pct": "20",
                "y_pct": "30",
                "width_pct": "25",
                "opacity": "0.75",
                "font_size": "14",
                "output_filename": "memo stamped",
            },
            content_type="multipart/form-data",
        )

        self.assertEqual(sign_response.status_code, 200)
        self.assertEqual(sign_response.mimetype, "application/pdf")
        self.assertIn("contract signed.pdf", sign_response.headers["Content-Disposition"])
        self.assertEqual(stamp_response.status_code, 200)
        self.assertEqual(stamp_response.mimetype, "application/pdf")
        self.assertIn("memo stamped.pdf", stamp_response.headers["Content-Disposition"])

    def test_redact_preview_returns_rendered_page_images(self):
        page = self.client.get("/redact-pdf")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Draw redaction boxes", page.data)
        self.assertIn(b"redact-tool.js", page.data)

        response = self.client.post(
            "/redact-pdf/preview",
            data={"pdf": (make_text_pdf(), "source.pdf")},
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertTrue(payload["ok"])
        self.assertEqual(len(payload["pages"]), 2)
        self.assertEqual(payload["pages"][0]["page"], 1)
        self.assertTrue(payload["pages"][0]["image"].startswith("data:image/jpeg;base64,"))

    def test_server_quota_can_block_free_exports(self):
        os.environ["DOCOS_SERVER_QUOTAS_ENABLED"] = "1"
        previous_limit = docos.FREE_EXPORTS_PER_DAY
        docos.FREE_EXPORTS_PER_DAY = 1
        Path(docos.QUOTA_DB_PATH).unlink(missing_ok=True)
        docos._quota_db_ready = False
        try:
            first = self.client.post(
                "/compress/build",
                data={"pdf": (make_pdf(), "one.pdf"), "mode": "standard"},
                content_type="multipart/form-data",
            )
            docos._quota_db_ready = False
            second = self.client.post(
                "/compress/build",
                data={"pdf": (make_pdf(), "two.pdf"), "mode": "standard"},
                content_type="multipart/form-data",
            )
        finally:
            os.environ.pop("DOCOS_SERVER_QUOTAS_ENABLED", None)
            docos.FREE_EXPORTS_PER_DAY = previous_limit
            Path(docos.QUOTA_DB_PATH).unlink(missing_ok=True)
            docos._quota_db_ready = False

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 429)

    def test_failed_export_does_not_consume_server_quota(self):
        os.environ["DOCOS_SERVER_QUOTAS_ENABLED"] = "1"
        previous_limit = docos.FREE_EXPORTS_PER_DAY
        docos.FREE_EXPORTS_PER_DAY = 1
        Path(docos.QUOTA_DB_PATH).unlink(missing_ok=True)
        docos._quota_db_ready = False
        try:
            failed = self.client.post(
                "/compress/build",
                data={"pdf": (BytesIO(b"not a pdf"), "bad.pdf"), "mode": "standard"},
                content_type="multipart/form-data",
            )
            successful = self.client.post(
                "/compress/build",
                data={"pdf": (make_pdf(), "good.pdf"), "mode": "standard"},
                content_type="multipart/form-data",
            )
        finally:
            os.environ.pop("DOCOS_SERVER_QUOTAS_ENABLED", None)
            docos.FREE_EXPORTS_PER_DAY = previous_limit
            Path(docos.QUOTA_DB_PATH).unlink(missing_ok=True)
            docos._quota_db_ready = False

        self.assertGreaterEqual(failed.status_code, 400)
        self.assertEqual(successful.status_code, 200)

    def test_production_setup_is_admin_only(self):
        with patch.dict(os.environ, {"FLASK_ENV": "production"}, clear=False):
            public_setup = self.client.get("/setup")
            public_tools = self.client.get("/api/tools").get_json()["tools"]
            public_dashboard = self.client.get("/")

            with self.client.session_transaction() as admin_session:
                admin_session["docos_admin_authenticated_at"] = time.time()
                admin_session["docos_admin_token_mark"] = docos._admin_token_mark(docos._admin_token())
            admin_setup = self.client.get("/setup")

        self.assertEqual(public_setup.status_code, 404)
        self.assertFalse(any(tool["slug"] == "/setup" for tool in public_tools))
        self.assertNotIn(b'href="/setup"', public_dashboard.data)
        self.assertEqual(admin_setup.status_code, 200)

    @on_a_limited_host
    def test_batch_convert_requires_pro(self):
        response = self.client.post(
            "/batch/convert",
            data={"pdfs": [(make_pdf(), "one.pdf")]},
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn(b"Activate DocOS Pro", response.data)

    def test_batch_pdf_to_docx_with_pro_license(self):
        token = self.activate_pro()
        response = self.client.post(
            "/batch/convert",
            data={
                "entitlement_token": token,
                "conversion": "pdf-to-docx",
                "pdfs": [(make_pdf(), "one.pdf"), (make_pdf(2), "two.pdf")],
            },
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 200)
        names = zip_names(response)
        self.assertIn("one.docx", names)
        self.assertIn("two.docx", names)
        self.assertIn("docos-batch-report.csv", names)

    def test_license_status_accepts_verified_entitlement(self):
        token = self.activate_pro()
        response = self.client.post("/api/license/status", json={"token": token})

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertTrue(payload["ok"])
        self.assertTrue(payload["active"])
        self.assertEqual(payload["plan"], "pro")

    def test_stripe_checkout_session_creation_uses_api_when_configured(self):
        class FakeStripeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self):
                return b'{"url":"https://checkout.stripe.com/c/test"}'

        env = {
            "DOCOS_STRIPE_SECRET_KEY": "sk_test_123",
            "DOCOS_PAYMENTS_ENABLED": "1",
            "DOCOS_STRIPE_MONTHLY_PRICE_ID": "price_monthly_123",
            "DOCOS_PUBLIC_URL": "https://docos.example",
        }
        with patch.dict(os.environ, env, clear=False), patch("app.url_request.urlopen", return_value=FakeStripeResponse()) as mocked:
            response = self.client.post("/api/checkout/start", json={"plan": "monthly"})

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["provider"], "stripe")
        self.assertEqual(payload["checkout_url"], "https://checkout.stripe.com/c/test")
        self.assertTrue(mocked.called)
        stripe_request = mocked.call_args[0][0]
        request_body = stripe_request.data.decode("utf-8")
        self.assertIn("line_items%5B0%5D%5Bprice%5D=price_monthly_123", request_body)
        self.assertIn("metadata%5Bdocos_plan%5D=monthly", request_body)
        self.assertIn("success_url=https%3A%2F%2Fdocos.example%2Fpro%23checkout%3Dsuccess%26session_id%3D%7BCHECKOUT_SESSION_ID%7D", request_body)

    def test_stripe_checkout_session_uses_annual_price(self):
        class FakeStripeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self):
                return b'{"url":"https://checkout.stripe.com/c/annual"}'

        env = {
            "DOCOS_STRIPE_SECRET_KEY": "sk_test_123",
            "DOCOS_STRIPE_MONTHLY_PRICE_ID": "price_monthly_123",
            "DOCOS_PAYMENTS_ENABLED": "1",
            "DOCOS_STRIPE_ANNUAL_PRICE_ID": "price_annual_123",
            "DOCOS_PUBLIC_URL": "https://docos.example",
        }
        with patch.dict(os.environ, env, clear=False), patch("app.url_request.urlopen", return_value=FakeStripeResponse()) as mocked:
            response = self.client.post("/api/checkout/start", json={"plan": "annual"})

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["plan"], "annual")
        request_body = mocked.call_args[0][0].data.decode("utf-8")
        self.assertIn("line_items%5B0%5D%5Bprice%5D=price_annual_123", request_body)
        self.assertIn("metadata%5Bdocos_plan%5D=annual", request_body)

    def test_license_recovery_privacy_and_redeem(self):
        license_key = docos._create_license(email="recover@example.com")
        self.assertTrue(license_key.startswith("DOCOS-PRO-"))
        env = {
            "DOCOS_SMTP_HOST": "smtp.example.com",
            "DOCOS_LICENSE_FROM_EMAIL": "licenses@example.com",
            "DOCOS_PUBLIC_URL": "https://docos.example",
        }
        sent = []

        def fake_send(email, activation_url):
            sent.append((email, activation_url))
            return True

        with patch.dict(os.environ, env, clear=False), patch("app._send_recovery_email", side_effect=fake_send):
            unknown = self.client.post("/api/license/recover", json={"email": "unknown@example.com"})
            known = self.client.post("/api/license/recover", json={"email": "recover@example.com"})

        self.assertEqual(unknown.status_code, 200)
        self.assertEqual(known.status_code, 200)
        self.assertEqual(unknown.get_json()["message"], known.get_json()["message"])
        self.assertEqual(len(sent), 1)
        token = sent[0][1].split("recovery_token=", 1)[1]
        redeemed = self.client.post("/api/license/redeem-recovery", json={"token": token})

        self.assertEqual(redeemed.status_code, 200)
        payload = redeemed.get_json()
        self.assertTrue(payload["ok"])
        self.assertTrue(payload["token"])
        replay = self.client.post("/api/license/redeem-recovery", json={"token": token})
        self.assertEqual(replay.status_code, 400)
        self.assertIn("used", replay.get_json()["error"].lower())

    def test_license_recovery_requires_smtp_and_rejects_bad_token(self):
        with patch.dict(os.environ, {"DOCOS_SMTP_HOST": "", "DOCOS_LICENSE_FROM_EMAIL": ""}, clear=False):
            response = self.client.post("/api/license/recover", json={"email": "buyer@example.com"})

        invalid = self.client.post("/api/license/redeem-recovery", json={"token": "bad"})

        self.assertEqual(response.status_code, 503)
        self.assertTrue(response.get_json()["setup_required"])
        self.assertEqual(invalid.status_code, 400)

    def test_license_recovery_rejects_expired_token(self):
        license_key = docos._create_license(email="expired@example.com")
        self.assertTrue(license_key.startswith("DOCOS-PRO-"))
        row = docos._find_active_license_for_email("expired@example.com")
        token = docos._recovery_token_for_license(row)
        original_ttl = docos.LICENSE_RECOVERY_TTL_SECONDS
        try:
            docos.LICENSE_RECOVERY_TTL_SECONDS = -1
            response = self.client.post("/api/license/redeem-recovery", json={"token": token})
        finally:
            docos.LICENSE_RECOVERY_TTL_SECONDS = original_ttl

        self.assertEqual(response.status_code, 400)
        self.assertIn("expired", response.get_json()["error"].lower())

    def test_stripe_webhook_creates_license_and_is_idempotent(self):
        os.environ["DOCOS_STRIPE_WEBHOOK_SECRET"] = "whsec_test"
        body = json.dumps(
            {
                "id": "evt_test_launch",
                "type": "checkout.session.completed",
                "data": {
                    "object": {
                        "id": "cs_test_launch",
                        "amount_total": 900,
                        "currency": "usd",
                        "customer": "cus_test_launch",
                        "subscription": "sub_test_launch",
                        "metadata": {"docos_plan": "annual"},
                        "customer_details": {"email": "buyer@example.com"},
                    }
                },
            },
            separators=(",", ":"),
        ).encode("utf-8")
        timestamp = str(int(time.time()))
        signature = docos.hmac.new(
            os.environ["DOCOS_STRIPE_WEBHOOK_SECRET"].encode("utf-8"),
            f"{timestamp}.{body.decode('utf-8')}".encode("utf-8"),
            docos.hashlib.sha256,
        ).hexdigest()
        headers = {"Stripe-Signature": f"t={timestamp},v1={signature}"}
        try:
            first = self.client.post("/api/webhooks/stripe", data=body, headers=headers)
            second = self.client.post("/api/webhooks/stripe", data=body, headers=headers)
        finally:
            os.environ.pop("DOCOS_STRIPE_WEBHOOK_SECRET", None)

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.get_json()["status"], "fulfilled")
        self.assertEqual(first.get_json()["payment_id"], second.get_json()["payment_id"])
        payment = docos._payment_event_by_provider_id("stripe", "cs_test_launch")
        self.assertEqual(payment["customer_id"], "cus_test_launch")
        self.assertEqual(payment["subscription_id"], "sub_test_launch")
        self.assertEqual(payment["plan"], "annual")

    def test_stripe_billing_portal_session_creation(self):
        class FakeStripeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self):
                return b'{"url":"https://billing.stripe.com/session/test"}'

        payment = docos._handle_completed_payment(
            "stripe",
            "cs_portal_test",
            email="portal@example.com",
            amount="900",
            currency="usd",
            event_type="checkout.session.completed",
            customer_id="cus_portal_test",
            subscription_id="sub_portal_test",
            plan="monthly",
        )
        self.assertEqual(payment["status"], "fulfilled")
        redeemed = self.client.post("/api/checkout/redeem", json={"session_id": "cs_portal_test", "email": "portal@example.com"})
        token = redeemed.get_json()["token"]
        env = {
            "DOCOS_STRIPE_PORTAL_ENABLED": "1",
            "DOCOS_STRIPE_SECRET_KEY": "sk_test_123",
            "DOCOS_PUBLIC_URL": "https://docos.example",
        }
        with patch.dict(os.environ, env, clear=False), patch("app.url_request.urlopen", return_value=FakeStripeResponse()) as mocked:
            response = self.client.post("/api/billing/portal", json={"token": token})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["portal_url"], "https://billing.stripe.com/session/test")
        request_body = mocked.call_args[0][0].data.decode("utf-8")
        self.assertIn("customer=cus_portal_test", request_body)

    def test_billing_portal_rejects_invalid_entitlement(self):
        response = self.client.post("/api/billing/portal", json={"token": "bad"})

        self.assertEqual(response.status_code, 403)

    def test_checkout_redeem_activates_completed_stripe_session(self):
        os.environ["DOCOS_STRIPE_WEBHOOK_SECRET"] = "whsec_test"
        session_id = "cs_test_redeem"
        body = json.dumps(
            {
                "id": "evt_test_redeem",
                "type": "checkout.session.completed",
                "data": {
                    "object": {
                        "id": session_id,
                        "amount_total": 900,
                        "currency": "usd",
                        "customer_details": {"email": "redeem@example.com"},
                    }
                },
            },
            separators=(",", ":"),
        ).encode("utf-8")
        timestamp = str(int(time.time()))
        signature = docos.hmac.new(
            os.environ["DOCOS_STRIPE_WEBHOOK_SECRET"].encode("utf-8"),
            f"{timestamp}.{body.decode('utf-8')}".encode("utf-8"),
            docos.hashlib.sha256,
        ).hexdigest()
        headers = {"Stripe-Signature": f"t={timestamp},v1={signature}"}
        try:
            webhook = self.client.post("/api/webhooks/stripe", data=body, headers=headers)
            mismatch = self.client.post(
                "/api/checkout/redeem",
                json={"session_id": session_id, "email": "other@example.com"},
            )
            redeemed = self.client.post(
                "/api/checkout/redeem",
                json={"session_id": session_id, "email": "redeem@example.com"},
            )
        finally:
            os.environ.pop("DOCOS_STRIPE_WEBHOOK_SECRET", None)

        self.assertEqual(webhook.status_code, 200)
        self.assertEqual(webhook.get_json()["status"], "fulfilled")
        self.assertEqual(mismatch.status_code, 403)
        self.assertEqual(redeemed.status_code, 200)
        payload = redeemed.get_json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["plan"], "pro")
        self.assertTrue(payload["token"])
        status = self.client.post("/api/license/status", json={"token": payload["token"]})
        self.assertEqual(status.status_code, 200)
        self.assertTrue(status.get_json()["active"])

    def test_checkout_redeem_reports_pending_unknown_session(self):
        response = self.client.post(
            "/api/checkout/redeem",
            json={"session_id": "cs_test_pending", "email": "buyer@example.com"},
        )

        self.assertEqual(response.status_code, 202)
        self.assertTrue(response.get_json()["pending"])

    def test_webhooks_reject_invalid_json(self):
        with (
            patch.object(docos, "_verify_stripe_signature", return_value=True),
            patch.object(docos, "_verify_lemonsqueezy_signature", return_value=True),
        ):
            stripe = self.client.post("/api/webhooks/stripe", data="not-json")
            lemon = self.client.post("/api/webhooks/lemonsqueezy", data="not-json")

        self.assertEqual(stripe.status_code, 400)
        self.assertEqual(lemon.status_code, 400)
        self.assertEqual(stripe.get_json()["error"], "Invalid JSON.")
        self.assertEqual(lemon.get_json()["error"], "Invalid JSON.")

    def test_stripe_webhook_rejects_invalid_signature(self):
        with patch.dict(os.environ, {"DOCOS_STRIPE_WEBHOOK_SECRET": "whsec_test"}, clear=False):
            response = self.client.post(
                "/api/webhooks/stripe",
                data=b'{"id":"evt_bad","type":"checkout.session.completed"}',
                headers={"Stripe-Signature": "t=1700000000,v1=bad"},
            )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"], "Invalid signature.")

    def test_stripe_webhook_rejects_stale_valid_signature(self):
        body = b'{"id":"evt_stale","type":"checkout.session.completed"}'
        timestamp = str(int(time.time()) - 600)
        secret = "whsec_test"
        signature = docos.hmac.new(
            secret.encode("utf-8"),
            f"{timestamp}.{body.decode('utf-8')}".encode("utf-8"),
            docos.hashlib.sha256,
        ).hexdigest()
        with patch.dict(os.environ, {"DOCOS_STRIPE_WEBHOOK_SECRET": secret}, clear=False):
            response = self.client.post(
                "/api/webhooks/stripe",
                data=body,
                headers={"Stripe-Signature": f"t={timestamp},v1={signature}"},
            )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"], "Invalid signature.")


if __name__ == "__main__":
    main()
