# Security Policy

## Supported Version

Security fixes are applied to the current `main` branch. Public deployments should track the latest tested release and keep container dependencies patched.

## Reporting A Vulnerability

Do not open a public issue for a suspected vulnerability. Send a concise report through a [private GitHub security advisory](https://github.com/bugwishperer18/docos/security/advisories/new) or to the support address configured for the deployment. Include the affected route, reproduction steps, impact, and any relevant request IDs. Do not include real customer documents or secrets.

Allow time for acknowledgement and remediation before public disclosure. DocOS does not currently operate a paid bug-bounty program.

## Security Boundaries

- Uploaded documents are processed for the request and are not intentionally retained.
- Hosted deployments persist operational records such as hashed quota identifiers, a daily keyed hash of each exporting network address, aggregate analytics, and license/payment references. They do not intentionally store document contents or filenames.
- Document jobs, page previews, and metadata inspection run in bounded child processes when `DOCOS_ISOLATE_PROCESSING=1`. The container image turns this on.
- Outside production, DocOS answers only to addresses, local-only names, and the hosts in `DOCOS_ALLOWED_HOSTS` or `DOCOS_PUBLIC_URL`.
- Payment webhooks are refused until their signing secret is set, in every environment.
- Production setup details and administrative pages require an administrator session or token.
- Visual redaction exports rasterized pages so covered source text is removed from the resulting PDF.

No public service can be guaranteed impossible to compromise. Highly sensitive deployments should use dedicated infrastructure, restricted network access, encrypted backups, centralized monitoring, and an independent penetration test before accepting regulated documents.
