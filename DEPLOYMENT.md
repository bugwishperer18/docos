# DocOS Deployment Checklist

Use this before publishing DocOS to a public host.

## Repository

- Run `./scripts/preflight.sh`.
- Confirm `git remote -v` points only to your own repository.
- Publish to a fresh GitHub repository with `./scripts/publish.sh https://github.com/YOUR_ACCOUNT/docos.git`.
- If multiple Python versions are installed, set `DOCOS_PYTHON=/path/to/python` for the publish scripts.
- Confirm the repository contains only DocOS branding and your own repository links.
- Keep `.env`, local databases, documents, generated ZIPs, and uploaded files out of git.

## Required Environment

Set these before production:

```bash
DOCOS_SECRET_KEY=long-random-secret
DOCOS_ADMIN_TOKEN=long-random-admin-token
DOCOS_COOKIE_SECURE=1
DOCOS_FORCE_HSTS=1
DOCOS_TRUST_PROXY=1
FLASK_ENV=production
```

Generate strong token values locally with:

```bash
./scripts/generate_secrets.sh
```

For Pro monetization:

```bash
DOCOS_PUBLIC_URL=https://your-docos-host.example.com
DOCOS_PAYMENTS_ENABLED=1
DOCOS_STRIPE_SECRET_KEY=sk_live_...
DOCOS_STRIPE_MONTHLY_PRICE_ID=price_monthly_...
DOCOS_STRIPE_ANNUAL_PRICE_ID=price_annual_...
DOCOS_STRIPE_PRICE_ID=price_monthly_fallback_...
DOCOS_STRIPE_PORTAL_ENABLED=1
DOCOS_STRIPE_PORTAL_RETURN_URL=https://your-docos-host.example.com/pro
DOCOS_CHECKOUT_URL=https://...
DOCOS_STRIPE_WEBHOOK_SECRET=whsec_...
DOCOS_LEMONSQUEEZY_WEBHOOK_SECRET=...
DOCOS_SUPPORT_EMAIL=support@example.com
DOCOS_SOURCE_URL=https://github.com/bugwishperer18/docos
DOCOS_LICENSE_DB=/var/data/docos/licenses.sqlite3
DOCOS_ANALYTICS_DB=/var/data/docos/analytics.sqlite3
DOCOS_RATE_LIMIT_DB=/var/data/docos/rate-limit.sqlite3
DOCOS_QUOTA_DB=/var/data/docos/quotas.sqlite3
DOCOS_SERVER_QUOTAS_ENABLED=1
DOCOS_FREE_LIMITS=1
DOCOS_BATCH_FREE_UNTIL=2027-03-31
DOCOS_FREE_EXPORTS_PER_DAY=10
DOCOS_FREE_BROWSERS_PER_ADDRESS=20
DOCOS_MAX_PDF_PAGES=500
DOCOS_MAX_PREVIEW_PAGES=80
DOCOS_STRIPE_WEBHOOK_TOLERANCE_SECONDS=300
DOCOS_AUTH_RATE_LIMIT_REQUESTS=5
DOCOS_AUTH_RATE_LIMIT_WINDOW_SECONDS=900
DOCOS_ISOLATE_PROCESSING=1
DOCOS_PROCESSOR_LIMITS=1
DOCOS_PROCESSOR_TIMEOUT_SECONDS=165
DOCOS_PROCESSOR_MEMORY_MB=768
DOCOS_PROCESSOR_CPU_SECONDS=150
DOCOS_PROCESSOR_MAX_OUTPUT_MB=200
DOCOS_WEB_WORKERS=2
DOCOS_MAX_CONCURRENT_JOBS=1
DOCOS_WEB_WORKER_MEMORY_MB=768
DOCOS_WEB_TIMEOUT_SECONDS=180
DOCOS_SETUP_PUBLIC=0
DOCOS_OPERATIONS_LOG=1
```

Only enable local folder automation on a trusted local instance:

```bash
DOCOS_ENABLE_WATCH_FOLDER=1
```

## Self-Hosted Address

A copy that is not in production mode accepts requests for an IP address, `localhost`, single-word names such as `nas`, and names ending in `.local`. To open it through another host name, list that name:

```bash
DOCOS_ALLOWED_HOSTS=docs.example.org
```

In production mode every host name is accepted unless this is set.

## Daily Limit And Batch

Production mode limits each browser to `DOCOS_FREE_EXPORTS_PER_DAY` exports and keeps Batch for Pro, because anyone can reach a public host. A copy outside production mode has neither limit. Set `DOCOS_FREE_LIMITS=0` to lift them on a host that only people you trust can reach. While `DOCOS_PAYMENTS_ENABLED=1`, the limits stay on.

The server counts exports by a signed cookie. A script that refuses the cookie looks like a new browser each time, so one network address may bring only `DOCOS_FREE_BROWSERS_PER_ADDRESS` browsers a day. A browser that has already exported today is not affected by others at its address. Raise the number if many people share one address. IPv6 addresses count by /64 network. This does not stop someone who can switch between many addresses or networks.

- **On Render** the address comes from `CF-Connecting-IP`, which Render's Cloudflare edge sets. `X-Forwarded-For` ends with Render's own balancer there.
- **On other hosts** it is the last address in `X-Forwarded-For`, so the proxy in front of DocOS must add the visitor's address. If a second proxy or a CDN stands in front of that one, visitors share its address and can use up the number together.
- When DocOS cannot tell a public address, it applies only the cookie limit and logs `client_address_unknown`.

The counts are in `DOCOS_QUOTA_DB`. Without a persistent disk they start again whenever the host restarts.

While Pro is not on sale, such a host opens Batch to everyone for a limited time and says so on the Batch page. The daily limit still applies, and Watch Folder still needs Pro. `DOCOS_BATCH_FREE_UNTIL` sets the last day as `YYYY-MM-DD`, by the server's clock. Without it, the date is `BATCH_FREE_UNTIL` in `app.py`. Leave it empty to end the offer now. After the last day, Batch leaves the menus, search and sitemap, and people with a license key can still use it at `/batch`.

## Host Checklist

- Serve behind HTTPS.
- Use a persistent disk for `DOCOS_LICENSE_DB`, `DOCOS_ANALYTICS_DB`, `DOCOS_RATE_LIMIT_DB`, and `DOCOS_QUOTA_DB`.
- Keep upload size and rate limits conservative. Request and sign-in limits count per network address, read as described under Daily Limit And Batch.
- Use a long random `DOCOS_ADMIN_TOKEN`. The sign-in limit does not stop someone who guesses from many addresses.
- Keep `DOCOS_MAX_CONCURRENT_JOBS` below `DOCOS_WEB_WORKERS`, so one worker stays free for pages and health checks. Extra jobs get a short "busy" message.
- Raise `DOCOS_PROCESSOR_MEMORY_MB` and `DOCOS_WEB_WORKER_MEMORY_MB` together. A document job cannot have more than the web worker that starts it, and every job fails if it asks for more. At 512, LibreOffice may not finish. A much higher value lets one job use up a small host's memory.
- OCR reads one page at a time in production mode, so it fits a host with 512 MB of memory. On a host with more memory and several cores, set `DOCOS_OCR_JOBS` to a higher number, or to `0` for every core, so long scans finish within the time limit.
- Keep Watch Folder disabled on public hosted deployments.
- Use Stripe or Lemon Squeezy for payment data; DocOS does not store card numbers.
- Sign in at `/admin/login`, then open `/setup` and confirm the production checklist. Keep `DOCOS_SETUP_PUBLIC=0` so operational details are not public.
- Sign in through `/admin/login`; never put admin or analytics tokens in a URL.
- Keep dependency auditing, Bandit, and repository secret scanning green in GitHub Actions.
- Run Gunicorn with `gunicorn --config gunicorn.conf.py app:app`; do not switch hosted processing back to threaded workers.
- For highly sensitive documents, place document processing in a separate private service/container with no control-plane secrets or persistent application volumes. The built-in child-process boundary is defense in depth, not a container or VM sandbox.

## Launch Smoke Test

Run these after deploy:

- `/health` returns service status, the deployed revision when the host provides one, and boolean readiness for the LibreOffice and OCR engines. It never exposes executable paths or secrets.
- `/setup` shows secure cookies, HSTS, admin token, and secret key as configured.
- `/pdf-converter` shows engine status.
- `/rotate-pdf` loads the dedicated rotation tool.
- `/pro` can verify a test license key and redeem a completed Stripe Checkout session after webhook fulfillment.
- `/api/webhooks/stripe` or `/api/webhooks/lemonsqueezy` rejects unsigned webhook requests.
- A successful document export includes `X-DocOS-Processor-Isolation: process` on hosted deployments.

## Operations

- Send application logs to a retained log service and alert on repeated `processor_failed`, `quota_release_failed`, HTTP 429, and HTTP 503 events. Operational event logs intentionally exclude document names and contents.
- Backups include the day's quota codes, which are keyed hashes of network addresses. Delete old backups.
- Create encrypted off-host backups with `python scripts/backup_state.py --output /secure/backups` and test restoration on a non-production host at least quarterly.
- Stop all DocOS processes before running `python scripts/restore_state.py BACKUP_DIRECTORY --confirm`.
- Rebuild promptly after High or Critical PDF, image, LibreOffice, OCRmyPDF, Ghostscript, or Tesseract security updates.
- Commission a third-party penetration test and deploy a separate processor security domain before marketing DocOS for regulated or highly sensitive public documents.

Or run the automated smoke test:

```bash
./scripts/smoke_test.sh https://your-docos-host.example.com
```
