# Changelog

Significant product and operational changes are documented here. Dates use UTC.

## Unreleased

- Added `compose.yaml`, so `docker compose up --build --detach` installs a copy on one computer that restarts with Docker. Hosted copies are unchanged.
- Batch is open to everyone on public hosts for a limited time, and its page says until when. The daily export limit still applies. Afterwards Batch leaves the menus unless Pro is on sale. `DOCOS_BATCH_FREE_UNTIL` changes the last day.
- The server now enforces the daily export limit on every public host, not only where `DOCOS_SERVER_QUOTAS_ENABLED=1` was set. Refusing cookies no longer avoids it: one network address may bring 20 browsers a day, which `DOCOS_FREE_BROWSERS_PER_ADDRESS` changes. The server keeps a keyed code for the address until the next day. Copies people run for themselves still have no limit.
- Each visitor to a copy on Render now has their own request and sign-in limits. Before, all visitors shared them, so one busy visitor could block everyone.
- Git now ignores DocOS state backups packed into one file, such as `.tar.gz`, so `git add` no longer picks up their license and payment records.
- Fixed ordinary page visits sometimes resetting the sign-in limit early.
- Added an Android app that runs the tools on the phone, without a connection or permission to use the internet. It includes text recognition in English and Nepali, and Scan, which photographs papers. Word and PowerPoint conversion stay out of it. It looks like the site: the same colors, font, and controls, and the same lost-umbrella notice acting out each tool.
- Fixed the Docker image including DocOS state backups, with their license and payment records, when one was saved inside the project folder. If you built an image that way, delete it, including any copy in a registry, clear Docker's build cache with `docker builder prune --all`, and build again.
- Fixed the Docker image including `.env` files, keys, certificates, logs, and PDF, Word, PowerPoint, and ZIP files saved in subfolders of the project folder. From any folder, it also leaves out tar and 7z archives, such as a packed state backup, `compose.override.yaml`, `config.yaml`, another repository's `.git` folder, and documents and keys whose names end in capitals, such as `.PDF`. If you built an image with one inside, delete it and clear the build cache as above, and replace any password or key it held.
- OCR reads one page at a time on public hosts, so a scan of several pages no longer runs out of memory on a small server. Long scans take longer on a server with several cores and can reach the time limit; there, set `DOCOS_OCR_JOBS` to a higher number, or to `0` for every core. The example hosted settings now allow each job 768 MB, because Word conversion can fail at 512.

## 1.0.0 - 2026-12-24

The first tagged release.

- Fixed copies opened over plain HTTP in Safari, or at a home network address in any browser, showing pages without styles or working buttons.
- Fixed drawing redaction boxes on a copy opened at a home network address, and the page turning yellow while drawing in Safari.
- Fixed Redact, Flatten, and Images to PDF refusing their own starting settings in the browser, so their main buttons did not export.
- Fixed Redact refusing a box dragged past the edge of the page.
- A copy people run for themselves has no daily export limit and an open Batch. Public hosts keep both limits, and `DOCOS_FREE_LIMITS` changes the default.
- Messages about the daily limit mention Pro only where it is on sale, and the browser's meter follows `DOCOS_FREE_EXPORTS_PER_DAY`.
- Redesigned the site around one sheet of paper that each tool acts on: pointing at Sign signs it, and Redact covers its phone number. Dark mode, phones, and reduced motion are supported.
- Tool pages now share one layout: the file on the left, the settings beside it, and rarely used settings folded away. A file can be dropped anywhere on the page's form.
- The front page finds tools by everyday words, such as "shrink" for Compress.
- The download button is ready again after any change to the form, so a second try no longer needs a reload.
- Added the Instrument Sans font, served by DocOS, and a page for addresses that do not exist.
- Fixed hard-to-read white text on light blue buttons in dark mode.
- Licensed DocOS under the GNU AGPL, version 3, with a source code link in the site footer and on the Terms page. Copies that change DocOS can set `DOCOS_SOURCE_URL`.
- Added the missing license notices for code bundled inside pdf-lib and pdf.js.
- Added privacy-safe build revision and document-engine readiness signals to `/health` for exact production verification.
- Added a persistent, atomic hosted export quota ledger shared across web workers.
- Restricted production setup diagnostics to authenticated administrators.
- Added OCRmyPDF and Tesseract to the production container.
- Added privacy-safe document processor event logs and SQLite backup/restore tools.
- Added security and contribution policies.
- Updated pypdf, Pillow, gunicorn, ReportLab, and pypdfium2 to clear published advisories that have a fix.
- Fixed Orderly, Batch, and Watch Folder losing a document when two uploads share a name, and Orderly ignoring names that contain spaces.
- Rewrote Orderly. Form fields, bookmarks, and links now survive, and each document gets its own bookmark. Headers are upright and inside the page on rotated, cropped, and very small pages, long headers are shortened instead of running off the page, and Nepali headers are drawn correctly.
- Orderly now limits the header size to 6 to 16 points and each PDF to the same page limit as other tools, and explains when a file is damaged. Its contents page is now titled "Table of Contents".
- PDF library warnings are no longer written to the server log, because they can quote document text.
- Kept form fields, bookmarks, and links in Join, Split, Organize, Rotate, Crop, Metadata, Clean, Lock, and Unlock.
- Kept filled form values visible in Flatten, Redact, Compress, PDF to JPG, and page previews.
- Placed page numbers, stamps, signatures, and crop margins correctly on rotated pages and pages with a shifted origin.
- Accepted passwords in every tool that reads a PDF, including files encrypted with AES.
- Fixed links in a joined PDF opening a page of another document when both documents use the same link name.
- Switched Lock to AES-256 with a minimum of 8 characters.
- Added a permanent option to Crop, and explained that the default only hides content.
- Security checks now also run every week on `main`, and the secret scan has the access it needs on Dependabot pull requests.
- Added Nepali stamps, typed signatures, and page number labels with correct letter shaping. Typed signatures now use the same handwriting font on every host.
- Added Nepali OCR to the container, and a language list that shows only what the host can run.
- Added an OCR option for photographed pages with shadows or uneven light. It is off by default because it can lose faint text.
- OCR and Office-to-PDF conversion are now left out of menus, search, and the sitemap on a host that lacks their engines. They appear once OCRmyPDF or LibreOffice is installed.
- Join, Split, Rotate, and Organize now run in the browser, so those files are not uploaded. Page previews for them are drawn in the browser too, for documents of any length.
- Organize thumbnails now move when reordered, with buttons for touch screens and keyboards.
- Fixed pages that were wider than a phone screen: Convert, Sign, Stamp, and Setup. Tool pages on phones now reach the file picker sooner, and presets and engine details come after the main action.
- Fixed the site freezing when a browser opened a spare connection and sent nothing, which could happen on copies without a proxy in front.
- Updated production smoke checks for the administrator-only setup route.
- Closed the gaps found in the 23 December security review: isolated previews, isolated container defaults, required webhook secrets, host name checks, engine cleanup after timeouts, and stricter image and Office file checks. See `SECURITY_ASSESSMENT.md`.
- Limited simultaneous document jobs so pages and health checks stay responsive, and cut the memory used to redact, flatten, and strongly compress PDFs.
- Fixed OCRmyPDF receiving Python libraries built for a different Python version in the container.
- Stopped previews and form inspection from using the daily export allowance.

## 2026-08-09

- Added bounded process isolation for document operations and hardened production defaults.
- Added dark mode, visual PDF editors, browser tests, Stripe-first Pro workflows, recovery, and billing management.
- Expanded DocOS with PDF organization, conversion, protection, signing, stamping, OCR, redaction, forms, metadata, and batch tools.
