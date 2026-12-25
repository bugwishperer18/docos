# Contributing To DocOS

## Development

1. Create a virtual environment and install `requirements.txt`.
2. Install Node dependencies with `npm ci` for browser tests.
3. Run the app with `PORT=5001 python3 app.py`.
4. Keep document processing request-only. Do not add document retention, filename analytics, or raw client identifiers.

## Quality Gate

Run `./scripts/preflight.sh` before opening a pull request. Changes to routes, environment variables, privacy behavior, or deployment requirements must also update tests and operator documentation.

Keep changes focused, use the canonical tool registry for tool metadata, and provide actionable user-facing errors without stack traces. Security-sensitive changes should include misuse and failure-path tests.

## License

DocOS is licensed under `AGPL-3.0-only`. By contributing, you agree that your contribution is under the same license. Only add code, fonts, or libraries whose licenses are compatible with it, and include their notices.

## Security Reports

Follow [SECURITY.md](SECURITY.md). Do not disclose a suspected vulnerability in a public issue.
