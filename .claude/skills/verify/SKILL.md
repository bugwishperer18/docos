---
name: verify
description: Run DocOS and confirm a change works end to end, including the exported file. Use before calling any change done.
---

# Verify DocOS

```bash
python3 -m venv /tmp/docos-venv && /tmp/docos-venv/bin/pip install -r requirements.txt && npm ci
export DOCOS_PLAYWRIGHT_CHANNEL=chrome   # where Playwright cannot download a browser, as in Claude's cloud sessions
export DOCOS_SECRET_KEY=verify DOCOS_ANALYTICS_ENABLED=0 DOCOS_RATE_LIMIT_REQUESTS=1000
/tmp/docos-venv/bin/python -m unittest discover -s tests -p "test_*.py"
PORT=5001 /tmp/docos-venv/bin/python app.py &                        # a person's own copy
DOCOS_FREE_LIMITS=1 PORT=5002 /tmp/docos-venv/bin/python app.py &    # a public host's limits
npm run test:browser
DOCOS_BROWSER_SMOKE_URL=http://127.0.0.1:5002 npm run test:browser
```

Then use the tool you changed on a real PDF, such as `/samples/basic.pdf` on the running server, and open what it exports. Look at the page at 1280 px and 390 px, light and dark.

- `tests/awkward_pdfs.py` makes difficult files. Also try an encrypted, a damaged, and an unsupported one.
- After a redaction change, extract the text and confirm the covered words are gone.
- Do not count a mocked or half-connected flow as working.

Stop the servers. Report what you ran, what you saw, and what you could not check, such as a missing LibreOffice or OCR engine.
