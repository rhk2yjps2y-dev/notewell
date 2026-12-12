# Security Policy

QuillBird handles some of the most sensitive data there is, so we take security reports seriously.

## Reporting a vulnerability

Report vulnerabilities privately to the QuillBird security contact listed in your license
agreement. Please don't post details publicly.

Please include:
- a description of the issue and its impact
- steps to reproduce, or a proof of concept (no real patient data)
- the affected version or commit

We aim to acknowledge reports within **3 business days** and to share a fix timeline within **10 business days**. 

## Supported versions

Until 1.0, only the latest release gets security fixes.

## Deployment hardening checklist

See [docs/HIPAA.md](docs/HIPAA.md) for the full list of controls and your responsibilities.

- Bind to `127.0.0.1` (the default), or use HTTPS: `docker compose --profile https up -d`, your own
  TLS proxy, or `QUILLBIRD_TLS_CERTFILE` / `QUILLBIRD_TLS_KEYFILE`.
- Set `QUILLBIRD_REQUIRE_2FA=true`.
- Store the encryption key outside the data directory (`QUILLBIRD_ENCRYPTION_KEY`) and back it up
  separately.
- Review **Settings → Audit log** and run **Verify integrity** regularly.
- Keep `QUILLBIRD_RETENTION_DAYS` as short as your workflow allows.
- Encrypt the disk that holds `QUILLBIRD_DATA_DIR`.
- Use local providers (`whisper-local` and `ollama`), or make sure you have a BAA with any cloud provider you enable.
