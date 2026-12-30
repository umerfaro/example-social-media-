# Postroom defensive review · 2026-12-29

Reviewed the local HTTP boundary, uploads, OAuth state, post links, MCP input handling and installed Python dependencies. Tests used a temporary copy with isolated storage. No real account sign-in, paid generation, live publication or external delivery was tested.

## Changes

- Require the existing X-Manager header for private API reads as well as writes. Keep static files, local media display and browser OAuth redirects working. Reject unrelated browser origins and restrict cross-origin resource loading and referrers.
- Keep invalid request bodies and MCP arguments out of validation responses. Use the advertised MCP schemas for validation. Accept relative import names only.
- Reject chunked writes and cap known-length requests before parsing. The request limits are 16 MiB for ordinary requests and 513 MiB for multipart media including overhead. Individual media limits still apply. Clients should send Content-Length.
- Limit uploaded image decoding to PNG and JPEG, clean up failed file imports and drop stale OAuth verifiers. Display HTTPS links for published posts.

## Verification

47 Python tests, 14 JavaScript tests, 49 MCP tool schemas and mocked routes, and Chrome navigation at 1366 and 390 pixels passed. Both Python environments passed pip check. Chrome used empty test data and exercised navigation programmatically. Provider behavior was simulated.

## Remaining considerations

- pip-audit reported CVE-2026-137940 in Pillow 13.0.0. No calls to the affected ImageMath operations were found in Postroom. The [maintainer advisory](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9) lists 13.1.0 as patched. No compatible fixed wheel was available from the configured index. Update the pin and retest when available. The MCP environment had no reported advisories.
- Keep Postroom bound to 127.0.0.1. The manager header is a browser request guard, not authentication. Local processes with account access must be trusted. MCP confirmation is a client assertion. Require human approval in the client for publishing, replies and connection changes.
- Restart the local app and MCP client after updating, when no job is sending. This review did not restart the production queue or test native binaries for security issues.
