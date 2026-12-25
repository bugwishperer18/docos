# DocOS Security Assessment

Assessment date: 2026-09-25

## Scope And Limits

This is an authorized engineering security assessment of the DocOS source, local runtime, container configuration, and public deployment. It is not an independent third-party certification. Testing was non-destructive: no denial-of-service load, password cracking, payment attempts, or attempts to access another user's documents were performed.

The assessment covered request validation, browser security controls, document parser boundaries, temporary-file handling, payment and recovery endpoints, dependency and source scanning, safe live HTTP probes, and passive crawling with OWASP ZAP.

## Results

The initial passive ZAP crawl reached 111 URLs and reported no failed checks, 61 passed checks, and six warnings. Manual probes found no reflected script injection, permissive cross-origin data access, source-file traversal, TRACE support, or unsigned webhook acceptance. Several warnings represented defense-in-depth gaps and were remediated in this pass.

After deployment, a second passive baseline reached 52 URLs and reported 0 failed checks, 64 passed checks, and three warnings. The sensitive-URL, potential attribute-injection, and missing site-isolation warnings were resolved. The remaining cache warnings reflect the intentional `Cache-Control: no-store` policy. ZAP also flags public upload forms because they do not contain synchronizer tokens; DocOS instead rejects cross-site browser POSTs with Fetch Metadata and Origin validation, uses `SameSite=Lax` cookies, and keeps Pro entitlement tokens in browser storage. This is an accepted low-risk warning for stateless processing forms, not a blanket claim that CSRF is impossible.

| Severity | Finding | Resolution |
| --- | --- | --- |
| Medium | Pro forms and activation state could fall back to URL query parameters when JavaScript failed. | Forms now use POST and checkout/recovery state uses URL fragments, which are not sent to the server. |
| Medium | Cross-site browser requests could invoke public processing endpoints and consume resources. | Cross-site browser POSTs are rejected using Fetch Metadata and Origin validation; payment webhooks remain explicitly exempt and signature-verified. |
| Medium | Document parsers previously ran in the web worker process with application secrets in its environment. | Hosted jobs now run in short-lived child processes with a sanitized environment, private temporary workspace, timeout, output cap, and production resource limits. |
| Low | Sensitive account and recovery endpoints shared the broad API rate limit. | Admin login, license verification/recovery/redemption, and checkout redemption now use a stricter endpoint-scoped limit. |
| Low | Cross-origin process isolation headers were incomplete. | COOP, COEP, and CORP headers are now applied alongside CSP, HSTS, frame denial, and MIME protections. |
| Medium | Hosted export quotas were stored independently in each web worker and reset on restart. | Quotas now use an atomic SQLite reservation ledger on the persistent disk; failed exports release their reservation. |
| Low | Public setup diagnostics exposed deployment readiness details. | Production setup and status routes are now limited to an authenticated administrator by default and omitted from public navigation and sitemap output. |
| Low | Worker failures lacked structured, privacy-safe operational signals. | Processor outcomes now emit structured endpoint, status, duration, and error-class events without document identifiers. |

## Follow-up Review, 2026-12-23

A source review with local reproduction, including production settings. The live site and the built container were not tested.

| Severity | Finding | Resolution |
| --- | --- | --- |
| High if hosted | Page previews and metadata inspection parsed uploads in the web worker. | Both now run in the isolated processor. |
| Medium | The container ran without process isolation or job limits unless `FLASK_ENV=production` was set. | The image enables both by default. |
| Medium | Payment webhooks accepted unsigned events outside production when no secret was set. | A signing secret is always required. |
| Medium | Local copies answered to any host name, which allowed DNS rebinding. | Unknown host names are refused outside production. |
| Medium | OCR and Office engines kept running after their job timed out. | The child process stops its engines before it exits. |
| Medium | Images were accepted in any format Pillow reads, including EPS, which runs Ghostscript. | Only the offered image formats are decoded. |
| Low | Office files were sent to LibreOffice without a content check. | Content must match the file extension. |
| Low | Workers generated separate secret keys when none was set. | Gunicorn shares one generated key outside production. |
| Low | Malformed credentials and payloads caused server errors, and unexpected errors could show internal text. | Inputs are normalized and unexpected errors use a general message. |
| Low | Admin sessions continued after the admin token changed. | Sessions are tied to the current token. |
| Low | CI actions used movable version tags. | Actions are pinned to commits. |

## Document Worker Boundary

The built-in worker design materially reduces exposure: payment, SMTP, admin, analytics, and persistent license paths are removed from the child environment; each request gets a private temporary workspace; external engines are killed as a process group on timeout; and Gunicorn workers recycle after a bounded number of requests.

This is still a process boundary inside the same container and Unix account. A native parser compromise may be able to read files mounted in that container even when their paths are absent from the environment. Therefore, the built-in boundary is appropriate defense in depth for general document processing, but it is not the final architecture for highly sensitive government, legal, health, identity, or financial records.

For those documents, deploy a separate private processing service with:

- No Stripe, SMTP, admin, analytics, license, or session secrets.
- No persistent application database or user-controlled host paths mounted.
- A read-only root filesystem, per-job ephemeral volume, non-root user, dropped Linux capabilities, `no-new-privileges`, seccomp/AppArmor, and blocked outbound network access.
- A narrow authenticated job interface, hard input/output limits, queue concurrency limits, and automatic job deletion.
- Independently patched PDF, image, OCR, and LibreOffice images with vulnerability scanning and provenance attestations.

## Verification Performed

- Flask unit and route tests, including encrypted/damaged documents, page limits, decoded-image pixel limits, worker secret sanitization, timeout failure behavior, and Pro entitlement enforcement.
- Passive OWASP ZAP baseline against the public deployment plus safe XSS, traversal, CORS, TRACE, CSRF-origin, and webhook probes.
- Python compilation, JavaScript syntax checks, Bandit source scan, dependency audit, repository secret scan, and container configuration review.
- Browser and deployment smoke checks before release.

Docker Scout image CVE lookup was attempted but could not run because Docker Scout requires an authenticated Docker account on the assessment machine. Application dependencies were still checked with `pip-audit`, and the container was built and exercised locally as a non-root user. CI now builds the production image and uses a commit-pinned Trivy action to fail on fixable High or Critical OS and library vulnerabilities.

## Residual Work

- Commission a third-party penetration test from a provider with no implementation role before making a formal security assurance claim.
- Add a separate processor service before soliciting highly sensitive public documents.
- Connect the privacy-safe operational events to retained monitoring and alerts appropriate for the hosting provider.
- Keep base images and document engines patched; rebuild promptly for high-severity parser vulnerabilities.
- Re-run this assessment after material authentication, payment, upload, parser, or infrastructure changes.

No public web application can be guaranteed impossible to compromise. This report records tested controls and known limits; it does not guarantee security.
