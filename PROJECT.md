# DocOS Project Brief

## Product

DocOS is a private, all-in-one document toolkit for organizing, converting, editing, signing, protecting, and extracting information from PDFs. It serves individuals and small teams that need dependable document work without handing files to unrelated storage services.

The product should feel like one coherent operating surface, not a directory of disconnected utilities. Every tool should be understandable on first use and follow the same path: add a file, configure the operation, preview or review the result, and export.

## Product Promise

- Request-only processing with no intentional document storage.
- Clear disclosure when a public DocOS host receives files for processing.
- Open-source local engines where technically practical.
- Honest limitations instead of disabled or unreliable flows disguised as complete features.
- No limits on a copy people run for themselves. Public hosts can limit free use and may offer Pro for higher volumes.

## Primary Users

- Freelancers handling contracts, invoices, proposals, and client packets.
- Legal and administrative staff preparing, signing, redacting, and assembling records.
- Operations teams standardizing recurring document work.
- Privacy-conscious users who prefer a trusted local or self-hosted toolkit.

## Current Capabilities

### Organize

- Orderly bundles labeled PDFs with headers, pagination, and an optional table of contents.
- Join, Split, Organize, Rotate, Crop, Metadata, Number, and Forms cover page and field workflows.

### Convert And Extract

- Press creates compact PDFs from images with crop and rotation controls.
- Compress offers balanced, strong, rasterized, and target-size strategies.
- Convert supports PDF-to-JPG, PDF image extraction, text-based PDF-to-DOCX, and LibreOffice-backed Office-to-PDF.
- Text and OCR cover selectable and scanned document extraction.

### Protect And Finalize

- Lock and Unlock manage password security with explicit authorization requirements.
- Clean removes metadata and optional annotations.
- Flatten creates a reliable rasterized sharing copy.
- Redact permanently removes selected visual regions in a rasterized export.

### Sign And Brand

- Sign places drawn, typed, or uploaded signatures.
- Stamp places text or image overlays with position and opacity controls.

### Pro

- Batch supports multi-file compression, stamping, conversion, organization, locking, OCR, and trusted local folder runs.
- Stripe supports monthly and annual checkout, webhook fulfillment, access recovery, and hosted billing management.
- Admin tools support license and payment operations without storing document data.
- Hosted quotas, rate limits, analytics, and licensing use persistent SQLite state; backup and recovery exclude uploaded documents because document contents are never intentionally persisted.

## Technical Shape

- Runtime: Python and Flask with server-rendered HTML, CSS, and plain JavaScript.
- PDF processing: pypdf, pypdfium2, ReportLab, Pillow, and supporting libraries in `requirements.txt`.
- Optional engines: LibreOffice for Office conversion; OCRmyPDF and Tesseract for OCR.
- Persistence: SQLite for aggregate analytics, payment fulfillment, and license records only.
- Browser QA: Playwright interaction smoke tests at desktop and mobile sizes.
- Production: Gunicorn container deployment with Render configuration included.

`app.py` currently owns most application concerns. This is intentional for the present scale. Improve internal boundaries and shared helpers before introducing a framework migration.

## Sources Of Truth

- `AGENTS.md`: implementation conventions and safety rules.
- `app.py` `TOOL_REGISTRY`: canonical tools, aliases, categories, SEO, status, and Pro flags.
- `README.md`: user and operator overview.
- `DEPLOYMENT.md`: production launch checklist.
- `.env.example` and `render.yaml`: supported hosted configuration.
- `tests/` and `scripts/browser_smoke.mjs`: required behavior.

## Privacy Boundaries

- Uploaded files exist only for the active request and temporary processing window.
- Document contents and filenames must not enter analytics, licenses, payment records, or support logs.
- Aggregate analytics may record day, route, tool, event, and counts.
- A local self-hosted run can truthfully say files stay on that computer.
- A public deployment must say files are processed by that trusted host and are not intentionally stored.
- Watch Folder is a local automation capability and remains disabled on public hosts.

## Security Boundaries

- Validate file type, content signature, size, page count, image dimensions, page ranges, and user-supplied paths.
- Use temporary workspaces, sanitized output names, conservative subprocess timeouts, and isolated LibreOffice profiles.
- Hosted document jobs execute in bounded short-lived child processes with a minimal environment. Treat this as defense in depth; highly sensitive deployments should move processors into a separate private service with no control-plane secrets or persistent application volumes.
- Require signed Stripe webhooks and idempotent payment fulfillment.
- Hash license keys at rest and avoid returning them after initial creation.
- Use neutral license recovery responses and short-lived signed activation links.
- Enforce Pro and quota checks on the server as well as in the interface.
- Never describe the service as impossible to compromise; document concrete controls and residual limitations.

## Experience Principles

- Tool UI comes before explanatory and SEO content.
- Use consistent top navigation, trust messaging, upload zones, settings, previews, output naming, alerts, and export states.
- Provide visual page workflows when location or order matters; retain manual inputs as an accessible advanced fallback.
- Keep controls dense, predictable, keyboard-friendly, and responsive.
- Support both light and dark themes with persistent user preference and system-default detection.
- Errors should explain what happened and the next action without exposing internal traces.

## Commercial Model

- Free: core single-document tools and 10 exports per day by default.
- Pro: batch operations, higher-throughput workflows, billing management, and customer recovery.
- Stripe is the primary payment provider. Alternate webhook support may remain for compatibility.
- Pricing and support copy must be configurable and should not promise terms that are not operationally available.
- Monetization must never require storing customer documents or analyzing document contents.

## Known Limitations

- Target-size compression is best effort and may not reach an exact byte count.
- PDF-to-DOCX is text-oriented and does not reproduce complex layouts faithfully.
- Office-to-PDF depends on a correctly installed LibreOffice binary.
- OCR depends on host-installed engines and varies with scan quality and language data.
- Flattening and safe redaction can reduce text selectability because they rasterize pages.
- Embedded PDF preview depends on browser capabilities; a new-tab fallback must remain available.

## Quality Bar

A change is launch-ready when it preserves privacy and security boundaries, follows the shared tool flow, handles failure states, works in light and dark themes, and passes relevant unit and browser checks. Public behavior, environment variables, or deployment requirements must also be reflected in operator documentation and `/setup` readiness checks.

Before release, run focused tests during development, `./scripts/preflight.sh` from a clean worktree, browser smoke against the app, and the hosted smoke script after deployment. GitHub Actions on `main` is the final automated gate.
