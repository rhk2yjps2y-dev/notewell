# Security Policy

Quillbird handles some of the most sensitive data there is, so we take security reports seriously.

## Reporting a vulnerability

**Please do not open a public issue.** Report vulnerabilities privately through
[GitHub Security Advisories](https://github.com/rhk2yjps2y-dev/quillbird/security/advisories/new).

Please include:
- a description of the issue and its impact
- steps to reproduce, or a proof of concept (no real patient data)
- the affected version or commit

We aim to acknowledge reports within **3 business days** and to share a fix timeline within **10 business days**. We're happy to credit you in the advisory.

## Supported versions

Until 1.0, only the latest release gets security fixes.

## Deployment hardening checklist

- Bind to `127.0.0.1` (the default), or put Quillbird behind a TLS-terminating reverse proxy.
- Set `QUILLBIRD_API_TOKEN` if anyone but you can reach the server.
- Keep `QUILLBIRD_RETENTION_DAYS` as short as your workflow allows.
- Encrypt the disk that holds `QUILLBIRD_DATA_DIR`.
- Use local providers (`whisper-local` and `ollama`), or make sure you have a BAA with any cloud provider you enable.
