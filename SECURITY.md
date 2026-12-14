# Security Policy

## Security Architecture

- The local HTTP API binds exclusively to loopback (`127.0.0.1`) and rejects non-extension web origins (`http://`, `https://`).
- All protected endpoints require Bearer token authentication provisioned via explicit pairing.
- Raw webcam frames are processed in memory only and never persisted or logged.

## Reporting a Vulnerability

Please do not disclose security vulnerabilities in public issues. Report suspected vulnerabilities directly to the repository maintainers with reproduction steps and affected versions.
