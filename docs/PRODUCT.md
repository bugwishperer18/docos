# Product principles

Use these to decide what DocOS should do. `PROJECT.md` lists what it does today.

1. **Documents are not kept.** Contents and filenames never outlive the request, and never reach analytics, logs, licences, or support records.
2. **Say where the file goes.** A tool that runs in the browser says so and does not upload. A tool that uses the server says that too.
3. **One product, one flow.** Add a file, configure, preview, export. Every tool follows it.
4. **Honest limits.** Compression targets, Word conversion, and OCR are best effort, and the page says so. A missing engine is shown as missing.
5. **No limits on your own copy.** Limits and Pro are for public hosts.
6. **Pro sells volume, not safety.** Privacy and security are the same for everyone.
7. **Local and open first.** Prefer open-source engines that run on the host over outside services.
8. **Keep the current shape.** Improve helpers inside the Flask app before proposing a new framework.

When two conflict, document privacy comes first.
