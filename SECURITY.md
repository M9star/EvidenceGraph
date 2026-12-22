# Security Policy

## Reporting a vulnerability

Please do not open a public issue for a suspected vulnerability. Open a private security advisory for this repository with:

- affected component and version or commit
- reproduction steps
- impact and severity
- any proposed mitigation

If private security advisories are unavailable, contact the repository maintainer through a private channel instead of posting details publicly.

## Secret handling

Never place API keys or JWT signing secrets in source files, Compose defaults, issue reports, or test fixtures. Store local credentials in `.env`, revoke any credential that may have been exposed, and run `make secrets-check` before pushing.
