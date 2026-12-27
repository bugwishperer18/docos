# DocOS Agent Guide

## Project Overview

- DocOS is a Flask document toolkit focused on PDF organization, conversion, signing, protection, extraction, and batch work.
- The product promise is privacy-first document processing with no intentional document persistence.
- A self-hosted local run keeps files on the user's computer. A public deployment sends files to that DocOS host for request-time processing.
- Read `PROJECT.md` for product boundaries and `DEPLOYMENT.md` for production configuration.

## Start Here

1. Run `git status --short` and preserve user changes already in the worktree.
2. Read the relevant route in `app.py`, its template, attached scripts, and nearby tests before editing.
3. Check `TOOL_REGISTRY` in `app.py` before adding or renaming a tool or canonical route.
4. Keep the existing Flask architecture unless a request explicitly calls for a larger migration.
5. Finish with focused tests, then the full quality gates appropriate to the change.

## Common Commands

```bash
python3 -m pip install -r requirements.txt
PORT=5001 python3 app.py
python3 -m unittest discover -s tests -p "test_*.py"
PYTHONPYCACHEPREFIX=/tmp/docos-pycache python3 -m py_compile app.py orderly_bundle.py pdf_pages.py text_shapes.py
npm install
npm run test:browser
./scripts/preflight.sh
./scripts/smoke_test.sh http://127.0.0.1:5001
```

- Set `DOCOS_PYTHON=/absolute/path/to/python` when the default Python lacks project dependencies.
- Browser smoke uses Playwright and can use system Chrome with `DOCOS_PLAYWRIGHT_CHANNEL=chrome`. Start the server with `DOCOS_RATE_LIMIT_REQUESTS=1000`, because the test opens every page within a minute. Run it once as is and once with `DOCOS_FREE_LIMITS=1`.
- `scripts/preflight.sh` expects a clean worktree. Run focused checks while editing and full preflight after committing or from a clean worktree.

## Architecture

- `app.py`: Flask application, canonical tool registry, routes, processing helpers, persistent quotas, analytics, licensing, Stripe, setup checks, and response hardening.
- `scripts/backup_state.py` and `scripts/restore_state.py`: checksum-verified operational SQLite backup and recovery tools. Restore only while every app process is stopped.
- `orderly_bundle.py`: Orderly bundles, from readers to one finished PDF: page headers, contents pages, and one bookmark per document.
- `pdf_pages.py`: copies pages with their form fields, bookmarks and links, places overlays on rotated or cropped pages, and writes the finished PDF. `app.py` and `orderly_bundle.py` share it.
- `text_shapes.py`: draws Devanagari and other text that the built-in PDF fonts lack, using the fonts in `fonts/`. Use `measured_text` in `pdf_pages.py` when adding text to a page.
- `static/pdf-pages.js`: Join, Split, Rotate, and Organize in the browser. `static/pdf-pages-worker.js` runs it off the main thread, `static/local-tools.js` connects it to the forms, and `static/local-preview.js` draws the thumbnails. Tests run it in Node through `tests/run_pdf_pages.mjs`.
- `templates/_sheet.html`: the one illustration, a lost-umbrella notice drawn in HTML. `static/app.css` moves it according to `data-scene` on a parent element, so each tool acts on the same sheet. `templates/_icons.html` holds the tool icons.
- `static/stage.js`: the tool page. It accepts a file dropped anywhere on the form, and asks for one from the main button until there is one.
- `static/vendor/`: unmodified third-party browser libraries and the font. `static/vendor/README.md` lists versions and how to update them.
- `templates/`: server-rendered pages. All extend `_base.html`. A tool page extends `_tool.html` and fills its settings and work blocks. Link static files with `asset()`, which changes the address when the file changes.
- `static/`: shared behavior and per-tool visual editors.
- `tests/`: Flask and PDF operation coverage.
- `scripts/browser_smoke.mjs`: desktop and mobile interaction coverage.
- `android/`: the Android app, version 2 and later. It is written in Kotlin and does every job on the phone, with no internet permission. It shares only `fonts/` with the site, so a change to a tool or to the design here needs the same change there. `static/assetlinks.json` serves phones that still have version 1.0.0, which opened the site. Read `android/README.md` before changing either.
- `render.yaml`, `Dockerfile`, and `Procfile`: hosted deployment definitions.
- `compose.yaml`: a copy on one computer, built from the same `Dockerfile`. Hosts do not read it.

## Canonical Tool Model

- `TOOL_REGISTRY` is the source of truth for canonical slugs, aliases, categories, SEO fields, status, Pro gating, page heading (`smoke_text`), and the scene, caption, and search keywords for the front page. `HOME_GROUPS` places each tool on that page.
- Add tools to the registry before wiring dashboard cards, sitemap behavior, aliases, or route tests.
- Keep canonical URLs descriptive, such as `/compress-pdf`; retain legacy aliases only when existing links depend on them.
- Add export endpoints to `TOOL_ENDPOINTS` so analytics and server quota enforcement see successful tool runs.
- Preserve the standard flow: Add file, Configure, Preview or summary, Export.

## UI Conventions

- Reuse the established top bar, blue file panel, settings column, alerts, preview, and button styles.
- Keep operational screens compact and scannable. Do not turn tool pages into marketing landing pages.
- Prefer Lucide or existing project icons, familiar icon buttons, and tooltips for unfamiliar controls.
- The sheet is the only illustration. Give a new tool its own scene, showing truthfully what the tool does to the sheet. It is decorative: hide it from screen readers and never put information only in it.
- The sheet moves when someone points at a tool, chooses a setting, or drags a file. It moves by itself once, when the front page opens, and never under reduced motion.
- Use blue for the file panel and the main action, and yellow only on the sheet and the drop outline. Keep the file picker visible without scrolling on a phone.
- Keep cards at 8px radius or less and never nest cards inside cards.
- Make every submit path disable during processing, show a clear processing state, and recover after validation errors.
- Safari needs `-webkit-user-select` beside `user-select`. Pages must also work over plain HTTP on a home network, where browsers withhold functions such as `crypto.randomUUID`.
- Preserve responsive layouts and verify both desktop and mobile widths for visual-editor changes.
- Dark mode is site-wide. `static/theme-toggle.js` stores `light` or `dark` in `localStorage` under `docos:theme`; `app.py` injects the early theme bootstrap and shared toggle script.
- New colors must define readable light and dark states. Avoid hard-coded colors that disappear under either theme.

## PDF And File Safety

- Never persist uploaded document contents, filenames, or generated documents beyond the active request unless the user explicitly chooses a trusted local folder workflow.
- Use bounded upload size, pixel count, page count, preview scale, and batch size controls.
- Sanitize filenames and validate both extension and content where practical.
- Use OS-managed temporary directories and let context managers remove them.
- Do not expose stack traces or raw library errors. Map failures to actionable user-facing messages.
- Redaction must remove covered content by rasterizing the affected export. A black overlay on editable PDF content is not a safe redaction.
- Unlock requires the current password and permission. Do not add password guessing or bypass behavior.
- Treat encrypted, damaged, oversized, and unsupported files as expected validation cases.
- Keep advanced manual form inputs when adding visual editors so existing flows and tests remain compatible.

## Privacy And Product Copy

- Tools with `runs_in_browser` in `TOOL_REGISTRY` must never upload a file unless the user clicks the button that says so.
- Do not claim that files stay on the device when a hosted server performs the operation. Use request-only processing language for hosted features.
- Do not claim perfect compression targets, lossless Office conversion, or guaranteed OCR accuracy.
- Explain optional engine requirements directly: LibreOffice for Office conversion; OCRmyPDF and Tesseract for OCR.
- Keep tool copy concise: practical headline, one supporting sentence, privacy note, and honest limitation note.
- Analytics may store aggregate event counts only. Never add document contents, filenames, raw IP history, or per-user document history.

## Output And Entitlement Rules

- Default output names derive from the uploaded filename and append the service action before the extension.
- Keep server-generated download names sanitized even when the browser supplies an output name.
- `_free_limits_enabled()` decides whether a copy has limits. They are on in production mode, with server quotas, or while Pro is on sale, and off on a copy people run for themselves. `DOCOS_FREE_LIMITS` overrides the default.
- With limits on, free exports default to 10 per day. The browser meter always applies; in production mode the server also enforces it with a signed token. `DOCOS_FREE_BROWSERS_PER_ADDRESS` stops people who refuse the token. Take the visitor's address from `_client_address()`, because on Render `request.remote_addr` is Render's own balancer.
- With limits on, Batch is Pro-gated, except during the free offer. `_batch_offer_end()` decides that from `BATCH_FREE_UNTIL` or `DOCOS_BATCH_FREE_UNTIL`. The offer never lifts the daily limit or opens Watch Folder. Without an offer or Pro on sale, `_batch_listed()` keeps Batch out of the menus. Do not rely only on hidden UI; preserve server-side entitlement validation.
- Stripe is the primary checkout and billing path. Never log secrets, license keys, recovery tokens, or webhook signatures.
- License keys are hashed at rest. Recovery links use short-lived signed tokens and neutral request responses.

## Dependencies And Deployment

- Core Python dependencies are in `requirements.txt`; browser test dependencies are in `package.json`.
- DocOS is `AGPL-3.0-only`. Check that a new dependency, font, or copied file is compatible, and add its notice. Every page footer and `/terms` must keep the source link from `DOCOS_SOURCE_URL`.
- LibreOffice and OCR engines are optional host binaries. Features must degrade clearly when they are absent.
- Public deployments require a strong `DOCOS_SECRET_KEY`, HTTPS cookies, HSTS, proxy trust configuration, rate limiting, and conservative upload limits.
- License and analytics SQLite paths need persistent storage in production.
- Keep Watch Folder disabled on public hosts; enable it only for a trusted local instance.
- Sign in as an administrator, then validate production configuration at `/setup` without revealing secret values publicly.

## Definition Of Done

- Behavior is covered by a focused unit or browser test when practical.
- Python compiles and every `static/*.js` and `scripts/*.mjs` file passes `node --check`.
- Canonical and alias routes continue to return expected content.
- Visual changes pass desktop and mobile browser smoke without overlap or unreadable states.
- `git diff --check` is clean.
- Deployment, privacy, setup, and README copy are updated when public behavior or configuration changes.

## Things To Avoid

- Do not duplicate tool metadata across new hard-coded lists.
- Do not weaken redaction, password, entitlement, webhook, or path validation for convenience.
- Do not introduce persistent document storage as a side effect of analytics, retries, previews, or support tooling.
- Do not silently present unavailable local engines as working features.
- Do not rewrite unrelated files, generated data, or user changes.
- Do not add project history or third-party repository lineage to product copy or documentation.
