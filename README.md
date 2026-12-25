# DocOS

DocOS is a private document toolkit for organizing, converting, signing, stamping, locking, unlocking, joining, splitting, compressing, numbering, cleaning, extracting text, filling forms, OCR, flattening, redacting, and editing PDF metadata from one clean browser interface.

The app is designed for local-first document work. When you run DocOS on your own computer, files stay on your device. When you deploy DocOS to a public host, uploaded files are transmitted to that host for processing during the request and are not intentionally stored.

## Project Guidance

- `PROJECT.md` defines the product promise, architecture, privacy boundaries, and quality bar.
- `AGENTS.md` documents implementation conventions and verification requirements for coding agents.
- `.agents/skills/docos-development/SKILL.md` provides a reusable workflow for DocOS feature, test, security, and deployment work.

## Tools

- Orderly: build labeled PDF bundles with optional table of contents.
- Press: crop, rotate, and convert images to compact PDFs around a target file size.
- Compress: reduce PDF file size with stream optimization, rasterized compression, and optional target-size output.
- Organize: reorder, remove, and rotate PDF pages.
- Rotate: rotate every PDF page or selected page ranges.
- Metadata: view and update PDF title, author, subject, keywords, creator, and producer fields.
- Number: add clean page numbers with position, starting number, and style controls.
- Clean: remove document metadata and optional annotations before sharing a PDF.
- Text: extract selectable PDF text into a plain text file.
- Forms: inspect fillable PDF fields, enter values, and export a completed copy.
- OCR: make scanned PDFs searchable with OCRmyPDF and Tesseract on the DocOS host. The container includes English and Nepali. The page lists the languages installed on the host. For photographed pages with shadows, turn on the photo option, which needs OCRmyPDF 13.1 and Tesseract 5 or later. Check names, numbers and dates against the original.
- Join, Split, Rotate, and Organize run in the browser. Those files are not uploaded, and the tools keep working if the connection drops after the page loads. If the browser cannot handle a file, DocOS offers to send it to the host and waits for a click.
- Nepali text: stamps, typed signatures, and page number labels draw Devanagari with joined letters. This text is drawn as shapes, so it cannot be searched or copied from the PDF. The fonts in `fonts/` (Mukta and Kalam) use the SIL Open Font License.
- Flatten: finalize forms, signatures, stamps, and annotations into a rasterized sharing copy.
- Redact: burn black redaction areas into rasterized PDF pages so hidden content is removed.
- Join: merge PDFs in the order you choose.
- Split: split a PDF into independent PDF files.
- Convert: convert PDF pages to JPG, extract PDF images, export PDF text to DOCX, show local engine status, and use LibreOffice for Office-to-PDF conversions.
- Lock: encrypt PDFs with a password using AES-256.
- Unlock: remove PDF password security when you have the current password and permission.
- Sign: add a signature to a PDF.
- Stamp: add text or image overlays to a PDF.
- Batch: workflows for compressing, stamping, converting PDF pages to JPG or text-based DOCX, organizing, locking, OCR processing, and trusted local folder runs. A public host can reserve Batch for Pro or open it for a limited time.

## Run Your Own Copy

A copy you run yourself has every tool, no daily export limit, and an open Batch. It needs no account or settings.

With Docker, which includes LibreOffice and English and Nepali OCR. On a Mac or Windows, install [Docker Desktop](https://docs.docker.com/get-started/get-docker/) and open it first:

```bash
git clone https://github.com/bugwishperer18/docos.git
cd docos
docker compose up --build --detach
```

The first build downloads LibreOffice and the OCR engines, so it takes several minutes. Then open `http://127.0.0.1:5001`. DocOS keeps running in the background and starts again whenever Docker does. In the `docos` folder:

- Stop and remove it: `docker compose down`
- Update it: `git pull`, then `docker compose build --pull --no-cache`, then `docker compose up --detach`. This also updates LibreOffice and the OCR engines, so run it now and then for their security fixes.
- Use another port: put `DOCOS_PORT=5050` in a file named `.env`, then `docker compose up --detach`. Only the port is read from that file. Put any other DocOS setting under `environment:` in a `compose.override.yaml`.
- See what went wrong: `docker compose logs`

This copy is separate from any hosted DocOS. Documents are worked on in the container's memory and are gone when each request ends.

Or with Python 3.12, on Linux or macOS:

```bash
git clone --branch v1.0.0 --depth 1 https://github.com/bugwishperer18/docos.git
cd docos
python3.12 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
PORT=5001 ./run_app.sh
```

Open `http://127.0.0.1:5001`. Press Ctrl+C in the terminal to stop the Python version.

These commands answer only the computer they run on. Before you let other people reach a copy, read [DEPLOYMENT.md](DEPLOYMENT.md). A copy in production mode turns the daily limit and the Batch lock on unless you set `DOCOS_FREE_LIMITS=0`.

To enable Word to PDF and PowerPoint to PDF locally, install LibreOffice and make sure `soffice` or `libreoffice` is available on your `PATH`. DocOS shows these two converters only when it finds LibreOffice, and OCR only when it finds OCRmyPDF.

## Android App

The app in `android/` opens the DocOS site full screen from its own icon. It uses the phone's Chrome, or another browser that supports it, so every tool works as it does on the site:

- Join, Split, Rotate, and Organize run on the phone, and those files are not uploaded.
- Every other tool sends the file to the DocOS host for that request, as the site does.
- Finished files go to the phone's Downloads folder. The app has no permissions, and needs a connection to open.

See [android/README.md](android/README.md) to build, sign, or point it at your own host.

## Testing

```bash
python3 -m unittest discover -s tests -p "test_*.py"
PYTHONPYCACHEPREFIX=/tmp/docos-pycache python3 -m py_compile app.py orderly_bundle.py pdf_pages.py
```

Run the full publish preflight before pushing:

```bash
./scripts/preflight.sh
```

Run a smoke test after deployment:

```bash
./scripts/smoke_test.sh https://your-docos-host.example.com
```

After creating an empty GitHub repository, publish with:

```bash
./scripts/publish.sh https://github.com/YOUR_ACCOUNT/docos.git
```

If your machine has multiple Python versions, set `DOCOS_PYTHON=/path/to/python` before running the scripts.

## Production Configuration

Set these environment variables before deploying:

```bash
DOCOS_SECRET_KEY=use-a-long-random-secret
DOCOS_MAX_UPLOAD_MB=75
DOCOS_RATE_LIMIT_REQUESTS=120
DOCOS_RATE_LIMIT_WINDOW_SECONDS=60
DOCOS_AUTH_RATE_LIMIT_REQUESTS=5
DOCOS_AUTH_RATE_LIMIT_WINDOW_SECONDS=900
DOCOS_RATE_LIMIT_DB=/var/data/docos/rate-limit.sqlite3
DOCOS_MAX_PDF_PAGES=500
DOCOS_MAX_PREVIEW_PAGES=80
DOCOS_SERVER_QUOTAS_ENABLED=1
DOCOS_FREE_LIMITS=1
DOCOS_FREE_EXPORTS_PER_DAY=10
DOCOS_FREE_BROWSERS_PER_ADDRESS=20
DOCOS_FORCE_HSTS=1
DOCOS_ANALYTICS_ENABLED=1
DOCOS_ANALYTICS_DB=/tmp/docos-analytics.sqlite3
DOCOS_ANALYTICS_TOKEN=use-a-private-dashboard-token
DOCOS_LICENSE_DB=/tmp/docos-licenses.sqlite3
DOCOS_ADMIN_TOKEN=use-a-private-admin-token
DOCOS_LICENSE_TOKEN_TTL_DAYS=365
DOCOS_PUBLIC_URL=https://your-docos-host.example.com
DOCOS_PAYMENTS_ENABLED=0
DOCOS_STRIPE_SECRET_KEY=sk_test_...
DOCOS_STRIPE_MONTHLY_PRICE_ID=price_monthly_...
DOCOS_STRIPE_ANNUAL_PRICE_ID=price_annual_...
DOCOS_STRIPE_PRICE_ID=price_monthly_fallback_...
DOCOS_STRIPE_PORTAL_ENABLED=1
DOCOS_STRIPE_PORTAL_RETURN_URL=https://your-docos-host.example.com/pro
DOCOS_CHECKOUT_URL=https://checkout.example.com/docos-pro
DOCOS_STRIPE_WEBHOOK_SECRET=whsec_...
DOCOS_LEMONSQUEEZY_WEBHOOK_SECRET=...
DOCOS_SUPPORT_EMAIL=support@example.com
DOCOS_SOURCE_URL=https://github.com/bugwishperer18/docos
DOCOS_LICENSE_FROM_EMAIL=licenses@example.com
DOCOS_SMTP_HOST=smtp.example.com
DOCOS_SMTP_PORT=587
DOCOS_SMTP_USERNAME=...
DOCOS_SMTP_PASSWORD=...
DOCOS_ISOLATE_PROCESSING=1
DOCOS_PROCESSOR_TIMEOUT_SECONDS=165
DOCOS_PROCESSOR_MEMORY_MB=512
DOCOS_PROCESSOR_CPU_SECONDS=150
DOCOS_PROCESSOR_MAX_OUTPUT_MB=200
```

Generate strong local values for production tokens with:

```bash
./scripts/generate_secrets.sh
```

Use `gunicorn` in production:

```bash
gunicorn --config gunicorn.conf.py app:app
```

## Deploying

This repository includes:

- `Dockerfile` for container hosting.
- `compose.yaml` for a copy on one computer. Hosts do not use it.
- `render.yaml` for Render Blueprint deployment.
- `Procfile` for platforms that use a process file.

The Docker image installs LibreOffice so Office-to-PDF conversion can run without external upload services.

See `DEPLOYMENT.md` for the production checklist before publishing DocOS.

Before pushing to GitHub, run `./scripts/preflight.sh`. It checks tests, Python compilation, JavaScript syntax, Git state, CI files, and deployment files. Once an empty GitHub repo exists, `./scripts/publish.sh https://github.com/YOUR_ACCOUNT/docos.git` runs the local checks, configures `origin`, and pushes `main`.

DocOS has no daily export limit and leaves Batch open when it is not in production mode. `DOCOS_FREE_LIMITS=1` or `0` turns both limits on or off on any copy that is not selling Pro. In production mode the server enforces the daily allowance, `DOCOS_FREE_EXPORTS_PER_DAY`, with a signed browser token. `DOCOS_FREE_BROWSERS_PER_ADDRESS` limits how many browsers one network address can bring in a day, so refusing the token does not help. `DOCOS_SERVER_QUOTAS_ENABLED=1` or `0` turns this server check on or off. Quotas never use uploaded filenames or document contents.

## SEO URLs

DocOS includes indexable tool URLs for search and sharing:

- `/merge-pdf`
- `/split-pdf`
- `/compress-pdf`
- `/organize-pdf`
- `/rotate-pdf`
- `/crop-pdf`
- `/metadata-pdf`
- `/page-numbers`
- `/clean-pdf`
- `/pdf-to-text`
- `/fill-pdf`
- `/ocr-pdf`
- `/flatten-pdf`
- `/redact-pdf`
- `/pdf-converter`
- `/images-to-pdf`
- `/jpg-to-pdf`
- `/sign-pdf`
- `/watermark-pdf`
- `/protect-pdf`
- `/unlock-pdf`
- `/batch`

It also serves `/robots.txt` and `/sitemap.xml`.

## Privacy-Safe Analytics

DocOS includes self-hosted aggregate analytics at `/analytics`.

- Counts page views by canonical route.
- Counts successful and failed tool runs.
- Stores totals by day, event, route, and tool.
- Does not store filenames, document contents, cookies, raw IP addresses, user agents, or per-user histories.
- Sign in at `/admin/login` to view analytics in the same protected admin session.
- Automated exports can send `X-DocOS-Analytics-Token` to `/analytics.csv`; tokens are never accepted in URLs.

For persistent analytics on a host, point `DOCOS_ANALYTICS_DB` at a mounted disk path.

## Demo Files

DocOS serves built-in sample PDFs at `/samples/basic.pdf` and `/samples/form.pdf`. Tool pages with a single PDF upload show a “Try sample PDF” button so first-time users can test the workflow without choosing a personal document.

## Pro Licensing

DocOS includes a production-oriented Pro licensing foundation.

- `/pro` leads to Batch on a copy without free limits. Otherwise it shows Pro activation, recovery, and Stripe billing management when configured. Prices and checkout stay hidden, and `/api/checkout/start` refuses requests, until `DOCOS_PAYMENTS_ENABLED=1` is set.
- `/setup` shows local engine status, production security readiness, checkout/webhook wiring, recovery email, billing portal, and automation settings without exposing secret values. In production it is available only after administrator sign-in unless `DOCOS_SETUP_PUBLIC=1` is deliberately set.
- `/api/license/verify` verifies license keys server-side and returns a signed browser entitlement.
- `/api/license/status` validates saved entitlement tokens.
- `/api/license/recover` sends short-lived Pro activation links when SMTP is configured.
- `/api/billing/portal` opens Stripe's hosted customer portal for active Stripe Pro purchases.
- `/batch` provides these workflows, which need Pro while free limits are on and no free offer is running (see `DEPLOYMENT.md`): batch PDF compression, stamping, PDF-to-JPG conversion, text-based PDF-to-DOCX conversion, organizing, locking, OCR through a local OCRmyPDF/Tesseract installation, and Watch Folder runs for trusted local instances.
- Set `DOCOS_ENABLE_WATCH_FOLDER=1` only on a trusted local DocOS instance. Watch Folder scans one local source folder, ignores symlinks, processes up to 25 PDFs, and writes results into a new output subfolder without deleting source files.
- `/admin/licenses` lets an admin generate and revoke licenses. Set `DOCOS_ADMIN_TOKEN`, then sign in at `/admin/login`; state-changing forms use CSRF protection and tokens are never placed in URLs.
- License keys are stored as SHA-256 hashes. The raw key is shown only once after creation, and recovery links are short-lived and single-use.
- Prefer `DOCOS_STRIPE_SECRET_KEY`, `DOCOS_STRIPE_MONTHLY_PRICE_ID`, `DOCOS_STRIPE_ANNUAL_PRICE_ID`, and `DOCOS_PUBLIC_URL` for Stripe Checkout. `DOCOS_STRIPE_PRICE_ID` remains a backwards-compatible monthly fallback.
- Set `DOCOS_STRIPE_PORTAL_ENABLED=1` so active Stripe buyers can manage invoices, payment methods, and cancellation through Stripe's hosted customer portal.
- Set `DOCOS_CHECKOUT_URL` only as a fallback checkout URL when Stripe API checkout is not configured.
- `/api/webhooks/stripe` and `/api/webhooks/lemonsqueezy` record completed payment events after signature verification.
- Completed Stripe payment webhooks generate a Pro license automatically. Buyers can activate from the checkout return page using the same email address used at checkout.
- If SMTP is configured, buyers can recover Pro access by email without exposing raw license keys.

For persistent licenses on a host, point `DOCOS_LICENSE_DB` at a mounted disk path. Hosted quota state also needs a persistent `DOCOS_QUOTA_DB`; quota identifiers are keyed hashes of a random browser token or of a network address and the day, and do not contain filenames or document data.

## Backup And Recovery

Back up the four operational SQLite databases with `python scripts/backup_state.py --output /secure/backup/path`. The command uses SQLite's online backup API and writes a checksum manifest with restrictive file permissions. Store that directory in encrypted storage outside the application host.

To restore, stop every DocOS web process first, configure the destination database paths, then run `python scripts/restore_state.py /secure/backup/path/docos-state-TIMESTAMP --confirm`. Start DocOS and verify `/health`, administrator access, and a test export. Backups contain licensing/payment references and should be treated as confidential even though they do not contain uploaded documents.

## Security Notes

- Upload size is capped with `DOCOS_MAX_UPLOAD_MB`.
- Each network address has its own request limit. IPv6 addresses count by /64 network.
- Authentication and recovery endpoints use a stricter limit per address, shared by all web workers.
- Security headers are applied, including CSP, cross-origin isolation, frame denial, content sniffing protection, referrer policy, permissions policy, and optional HSTS.
- Browser cross-site POSTs are rejected before document processing begins.
- Temporary files are written to OS-managed temporary directories and removed after each request.
- File names are sanitized before use.
- Image processing uses a maximum pixel limit to reduce decompression-bomb risk.
- LibreOffice runs headless with an isolated temporary user profile.
- Hosted document jobs run in short-lived child processes with a sanitized environment, wall-clock timeout, output cap, and production CPU, memory, and file-descriptor limits.
- Hosted export quotas use an atomic persistent SQLite ledger shared by all web workers.
- Production setup diagnostics are administrator-only by default.
- Privacy-safe operational logs record processor endpoint, outcome, duration, and error class without filenames or document contents.

Process isolation is not the same as a separate security domain. For highly sensitive documents, run processing in a dedicated private container or service that has no payment, SMTP, admin, analytics, or license-database secrets and no persistent application volumes mounted. See `SECURITY_ASSESSMENT.md` for the current assessment and residual risks.

No public web application can be guaranteed impossible to compromise. Keep dependencies updated, run behind HTTPS, use host-level DDoS protection, and monitor logs for abusive traffic.

## License

Copyright (C) 2026 Sudeep Baral.

DocOS is free software under the [GNU Affero General Public License, version 3](LICENSE) only (`AGPL-3.0-only`). It comes with no warranty. The license applies from the version that added the `LICENSE` file; it does not cover earlier commits.

If you change DocOS and let other people use your copy over a network, the license requires you to offer them your copy's source code. The site footer and `/terms` link to it: set `DOCOS_SOURCE_URL` to the address of your version.

Some files keep their own licenses:

- Browser libraries in `static/vendor/`: MIT, Apache 2.0, and others listed in [static/vendor/README.md](static/vendor/README.md).
- Fonts in `fonts/`: SIL Open Font License 1.1, in [fonts/Kalam-OFL.txt](fonts/Kalam-OFL.txt) and [fonts/Mukta-OFL.txt](fonts/Mukta-OFL.txt).

Python packages, LibreOffice, OCRmyPDF, and Tesseract are installed separately under their own licenses.
