# Threat model

What to protect, and what not to over-engineer. To report a vulnerability, see [SECURITY.md](../SECURITY.md). For findings and tests, see [SECURITY_ASSESSMENT.md](../SECURITY_ASSESSMENT.md).

## What we protect, in order

1. **Uploaded documents.** Their contents and filenames.
2. **Redaction and passwords.** People rely on removed text being gone and locked files being locked.
3. **Payment, licence, and admin secrets.**
4. **The host.** Hostile files should not be able to take it over or exhaust it.

## What we expect to go wrong

| Threat | Required defence |
| --- | --- |
| A hostile file attacks a parser | Content checks, size and page limits, isolated child process, timeout |
| A document is left behind | Request-scoped temporary folders, no contents or filenames in logs |
| Redacted text can be recovered | Rasterize the page. Never only cover it |
| Another website posts to DocOS | Origin and Fetch Metadata checks |
| A site reaches a local copy through DNS | Host name allowlist outside production |
| A forged payment event | Signature always required |
| Limits or Pro bypassed in the browser | Enforce on the server |
| Heavy use exhausts a public host | Rate limits, quotas, job limits |

## Two settings, two levels

- **Your own copy:** one trusted person on their own machine or network. It has no quotas and may use Watch Folder.
- **A public host:** every visitor and file is untrusted. It needs isolation, limits, HTTPS, and a strong secret key. Watch Folder stays off.

Do not weaken the public host to make the local copy easier, or add friction to the local copy that only a public host needs.

## Known limit

Processing runs in a separate process but in the same container. That suits general documents. It is not enough for highly sensitive records, and we say so.

## Ask the maintainer first

Storing anything new, adding an outside service, changing redaction, unlock, licensing, or webhook checks, or relaxing an upload limit.
