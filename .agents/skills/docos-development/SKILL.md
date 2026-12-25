---
name: docos-development
description: Build, review, test, secure, and deploy the DocOS Flask document toolkit. Use for DocOS feature work, PDF tools, templates, visual editors, tool registry changes, privacy or security fixes, Pro licensing and Stripe flows, setup readiness, browser QA, and production publishing in the DocOS repository.
---

# DocOS Development

Use this workflow to make project-consistent DocOS changes without weakening document privacy, PDF safety, entitlement checks, or deployment readiness.

## Orient

1. Read the project-root `AGENTS.md` and `PROJECT.md`.
2. Run `git status --short`; preserve changes that were already present.
3. Locate the canonical entry in `app.py` `TOOL_REGISTRY`, the route, template, scripts, and relevant tests.
4. Read `DEPLOYMENT.md` and `.env.example` when changing public behavior, configuration, payments, email, databases, or host dependencies.

## Implement

- Keep one standard tool flow: Add file, Configure, Preview or summary, Export.
- Extend shared helpers and the canonical registry before creating another metadata list.
- Retain manual form inputs when adding a visual PDF editor so existing clients and tests remain compatible.
- Sanitize upload and output names; validate file content, bounds, ranges, passwords, and paths.
- Use temporary workspaces and request-scoped processing. Do not add document persistence.
- Make redaction remove content through rasterization. Never treat a cosmetic overlay as secure removal.
- Keep unlock permission-based and require the current password.
- Apply Pro and quota rules server-side, not only in JavaScript.
- Preserve the distinction between local-device processing and request-time processing on a public host.
- Add readable light and dark theme states for every new visual element.

## Integrate A Tool

When adding or changing a tool:

1. Update `TOOL_REGISTRY` with canonical slug, aliases, category, description, SEO, Pro flag, status, and smoke text.
2. Add or update routes and export endpoints; include export endpoints in `TOOL_ENDPOINTS`.
3. Reuse established template and static-script patterns.
4. Derive the output name from the uploaded file and append the action before the extension.
5. Add actionable encrypted, damaged, oversized, unsupported, and invalid-range errors.
6. Add focused Flask tests and browser coverage for meaningful interactions.
7. Update README, setup checks, environment examples, and deployment docs when the public contract changes.

## Handle Optional Engines

- Detect LibreOffice, OCRmyPDF, and Tesseract availability instead of assuming it.
- Disable unavailable actions with a precise setup message; do not leave a broken submit flow.
- Isolate and time-bound subprocess work.
- Describe conversion, compression, and OCR quality as best effort.

## Verify

Run the narrowest useful test first, then finish with:

```bash
python3 -m unittest discover -s tests -p "test_*.py"
PYTHONPYCACHEPREFIX=/tmp/docos-pycache python3 -m py_compile app.py orderly_bundle.py pdf_pages.py
node --check static/changed-file.js
git diff --check
```

For UI or interaction changes, run:

```bash
PORT=5001 python3 app.py
DOCOS_BROWSER_SMOKE_URL=http://127.0.0.1:5001 DOCOS_PLAYWRIGHT_CHANNEL=chrome npm run test:browser
```

Run `./scripts/preflight.sh` from a clean worktree before publishing. After deployment, run `./scripts/smoke_test.sh` against the public URL and inspect GitHub Actions through completion.

## Report

- State what changed and which tests ran.
- Call out missing host engines, production environment values, browser checks, or deployment verification explicitly.
- Never imply that a public deployment has updated unless the source push and deployment status were actually verified.
