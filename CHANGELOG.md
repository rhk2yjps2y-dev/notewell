# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed
- Local Whisper transcribes from memory; patient audio is no longer written to a temporary file
  (this also fixes transcription on Windows).
- **QuillBird is now proprietary software.** Versions after commit 4673c6a are no longer
  licensed under Apache 2.0. See [LICENSE](LICENSE), the draft [EULA](legal/EULA.md) and
  [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

### Added
- **Chromebook app:** the desktop app as a `.deb` for ChromeOS's Linux environment (x64 and
  ARM), built and tested in CI, including an install on Debian 12. See
  [docs/CHROMEBOOK.md](docs/CHROMEBOOK.md).
- **Chrome extension:** QuillBird in Chrome's side panel next to the EMR. Records the session,
  shows the note by section and inserts sections into EMR text boxes (button, right-click menu or
  `Alt+Shift+N`). Signs in with a bearer token kept only in memory. See
  [docs/CHROME_EXTENSION.md](docs/CHROME_EXTENSION.md).
- PT note templates (daily note, initial evaluation, progress report, discharge summary).
- **Desktop app for clinic laptops** (macOS and Windows): runs QuillBird privately on
  `127.0.0.1`, keeps the encryption key in the OS keychain, bundles the Whisper model for offline
  transcription, and builds a `.dmg` and Windows installer in CI. See [docs/DESKTOP.md](docs/DESKTOP.md).
- **Settings › AI** for administrators: choose Claude or offline Ollama, store the Claude API key
  encrypted, and test the connection, without restarting.
- **Security controls for the HIPAA technical safeguards** ([docs/HIPAA.md](docs/HIPAA.md)):
  individual user accounts with administrator and clinician roles, first-run setup code,
  scrypt-hashed passwords with strength rules, optional or required TOTP two-factor
  authentication, account lockout and rate limiting, automatic sign-out after inactivity,
  server-side sessions in `HttpOnly`/`SameSite=Strict` cookies.
- AES-256-GCM encryption of transcripts, notes, labels and 2FA secrets at rest; existing data is
  encrypted automatically on upgrade.
- Per-user visits, so clinicians only see their own.
- Tamper-evident, append-only audit log (HMAC hash chain) with a viewer, integrity check and CSV export.
- Security headers (CSP, HSTS over HTTPS, frame and referrer policies), cross-site request blocking,
  `no-store` caching, built-in TLS options and a Caddy HTTPS profile for Docker Compose.
- Settings panel with account, users and audit log tabs.
- Appearance settings: light/dark/system theme and a color wheel for the accent color.
- Dependency vulnerability scanning in CI.

### Changed
- Cleaner, more minimal interface with a blue, black and white default palette.
- `/docs` API documentation is off by default (`QUILLBIRD_ENABLE_API_DOCS`).

### Removed
- `QUILLBIRD_API_TOKEN` shared token, replaced by user accounts.

- Renamed the project from Notewell to **QuillBird**: package `quillbird`, command `quillbird`,
  settings prefix `QUILLBIRD_` (was `NOTEWELL_`), new logo.
- Redesigned interface with live waveform, drag-and-drop audio and per-section copy.

### Fixed
- Pin `av<19` so local Whisper transcription works.
- Clear error messages when the Whisper model can't load.

## [0.1.0] - 2026-12-12

### Added
- Browser recording with consent gate, pause/resume and timer; audio file upload; transcript pasting.
- Transcription with local faster-whisper or any OpenAI-compatible `/v1/audio/transcriptions` server.
- Note generation with Claude or a local Ollama model.
- Templates: SOAP, History & Physical, Progress, Therapy (DAP) and Patient visit summary.
- Visit history in SQLite with automatic retention purging.
- Optional bearer-token protection.
- Docker image, Compose file with an Ollama profile, and CI/CodeQL/release workflows.
