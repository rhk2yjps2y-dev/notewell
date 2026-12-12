<div align="center">

# 🩺 QuillBird

**The private AI scribe for physical therapy clinics, running on the clinic's own computers.**
Record a session → transcribe it → get a draft PT note you can review, edit and paste into your EHR.

**[Website](https://quillbird.github.io/)** · **[Desktop app](docs/DESKTOP.md)** · **[Chromebook](docs/CHROMEBOOK.md)** · **[Chrome extension](docs/CHROME_EXTENSION.md)** · **[Development](docs/DEVELOPMENT.md)**

[![CI](https://github.com/rhk2yjps2y-dev/quillbird/actions/workflows/ci.yml/badge.svg)](https://github.com/rhk2yjps2y-dev/quillbird/actions/workflows/ci.yml)
[![License: Proprietary](https://img.shields.io/badge/License-Proprietary-black.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/)

</div>

> [!WARNING]
> QuillBird drafts documentation. It is **not** a medical device and does not give medical advice.
> A licensed clinician must review every note before it enters a medical record. If you handle real
> patient data, **you** are responsible for HIPAA/GDPR compliance, including a BAA with any cloud
> provider you enable. See [docs/PRIVACY.md](docs/PRIVACY.md).

![QuillBird screenshot](docs/screenshot.png)

<details><summary>Dark mode, recording, and the color picker</summary>

![Dark mode](docs/screenshot-dark.png)
![Recording](docs/screenshot-recording.png)
![Appearance settings with a color wheel](docs/screenshot-colors.png)

</details>

## ✨ Features

- 🎙️ **One-click recording** with a live waveform, consent switch, pause and timer. You can also drag in an audio file or paste a transcript.
- 📝 **PT note templates:** daily note, initial evaluation, progress report / re-eval, discharge summary and a plain-language home exercise summary for the patient. General SOAP, H&P, progress and DAP templates are included too.
- ⏱️ **Billing-ready, not billing-guessing:** each intervention is listed with the minutes spoken in the session. QuillBird never assigns CPT codes or units; the therapist does.
- 🔒 **Fully local mode:** [faster-whisper](https://github.com/SYSTRAN/faster-whisper) for speech-to-text and [Ollama](https://ollama.com) for notes. No audio or text leaves your machine.
- ☁️ **Cloud mode:** [Claude](https://www.anthropic.com/claude) for high-quality notes. It's one environment variable to switch.
- ✏️ **Review and edit:** transcript and note side by side, autosave, regenerate with extra instructions, and copy the whole note or one section at a time.
- 🧩 **Chrome extension:** QuillBird in a side panel next to any web EMR. Record, then insert each note section straight into the matching EMR box (button, right-click or `Alt+Shift+N`).
- 💻 **Runs on clinic laptops:** Mac, Windows and Chromebook apps, with transcription on the device.
- ⌨️ **Keyboard shortcuts:** `N` new visit, `R` record or stop, `Ctrl/⌘ + Enter` generate.
- 🎨 **Make it yours:** a clean, minimal interface with light and dark mode and a color wheel for the accent color. It works on phones and tablets.
- 🛡️ **Built for HIPAA's technical safeguards:** individual accounts, optional two-factor authentication, account lockout, automatic sign-out, AES-256 encryption of every note at rest, a tamper-evident audit log and strict security headers. See [docs/HIPAA.md](docs/HIPAA.md).
- 🗂️ **Visit history** in a local SQLite file, with **automatic retention purging** (30 days by default).
- 🧱 **No telemetry.** Nothing phones home.
- 🐳 **Docker image** and Compose file, including an Ollama sidecar profile.

## 🚀 Quick start

### Docker (recommended)

```bash
git clone https://github.com/rhk2yjps2y-dev/quillbird.git && cd quillbird
cp .env.example .env              # pick your providers
docker compose up -d              # → http://localhost:8000
# fully local, with Ollama:
docker compose --profile local-llm up -d
docker compose exec ollama ollama pull llama3.1
```

### From source

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e '.[local]'         # includes faster-whisper
cp .env.example .env
quillbird                          # → http://127.0.0.1:8000
```

On first start, QuillBird prints a **one-time setup code** in its log. Open the app, enter the code and create the first administrator. Administrators add everyone else from **Settings → Users**.

For Claude, either sign in with `ant auth login` or set `ANTHROPIC_API_KEY` in `.env`.

## 💻 Chromebook and Chrome extension

- **Chromebook:** install the QuillBird `.deb` in ChromeOS's Linux environment and it runs on the Chromebook like on a laptop. See [docs/CHROMEBOOK.md](docs/CHROMEBOOK.md).
- **Chrome extension** ([`apps/chrome-extension`](apps/chrome-extension)): a side panel beside the EMR that records, shows the note in sections and inserts them into the EMR. Works in Chrome and Edge on Chromebooks, Macs and PCs. See [docs/CHROME_EXTENSION.md](docs/CHROME_EXTENSION.md).

## 📱 iPhone and iPad

- **Home Screen app:** open your QuillBird server in Safari, tap **Share › Add to Home Screen**. It opens full screen and caches nothing.
- **Native app** ([`apps/ios`](apps/ios)): connect to your QuillBird server, or run **entirely on the device** with Apple's on-device speech recognition and Apple Intelligence, with no server at all.

Publishing to the App Store is covered step by step in [docs/APP_STORE.md](docs/APP_STORE.md).

## ⚙️ Configuration

All settings are environment variables (or `.env`). The most useful ones are listed here; see [`.env.example`](.env.example) for the rest.

| Variable | Default | Description |
|---|---|---|
| `QUILLBIRD_TRANSCRIBER` | `whisper-local` | `whisper-local`, `openai-compatible` (any `/v1/audio/transcriptions` server), or `none` (paste transcripts) |
| `QUILLBIRD_WHISPER_MODEL` | `base.en` | faster-whisper model size (`tiny.en` … `large-v3`) |
| `QUILLBIRD_LLM_PROVIDER` | `anthropic` | `anthropic` or `ollama` |
| `QUILLBIRD_ANTHROPIC_MODEL` | `claude-opus-5-5` | Claude model ID |
| `QUILLBIRD_OLLAMA_MODEL` | `llama3.1` | Any model you've pulled in Ollama |
| `QUILLBIRD_RETENTION_DAYS` | `30` | Visits older than this are deleted at startup (`0` keeps them forever) |
| `QUILLBIRD_REQUIRE_2FA` | `false` | Require every user to set up two-factor authentication |
| `QUILLBIRD_SESSION_IDLE_MINUTES` | `15` | Automatic sign-out after this much inactivity |
| `QUILLBIRD_ENCRYPTION_KEY` | *(unset)* | Base64 key for encrypting notes. If unset, one is created in `data/secret.key`. **Back it up.** |
| `QUILLBIRD_TLS_CERTFILE` / `QUILLBIRD_TLS_KEYFILE` | *(unset)* | Serve HTTPS directly (or put a TLS proxy in front) |
| `QUILLBIRD_HOST` / `QUILLBIRD_PORT` | `127.0.0.1` / `8000` | Bind address |

## 🏗️ How it works

```
Browser (MediaRecorder) ──audio──▶ /api/transcribe ──▶ faster-whisper │ STT server
                                       │ transcript
                                       ▼
                        /api/visits/{id}/generate ──▶ Claude │ Ollama ──▶ draft note
                                       │
                                SQLite (data/quillbird.db)
```

The backend is a small [FastAPI](https://fastapi.tiangolo.com) app in [`src/quillbird`](src/quillbird), and the UI is dependency-free HTML/JS in [`src/quillbird/static`](src/quillbird/static). Interactive API docs are off by default; set `QUILLBIRD_ENABLE_API_DOCS=true` to serve them at `/docs` during development.

## 🗺️ Roadmap

- [ ] Speaker diarization (clinician and patient labels)
- [ ] Streaming note generation in the UI
- [ ] Custom templates editable from the UI
- [ ] Multi-language visits
- [ ] FHIR `DocumentReference` export
- [x] Desktop app for clinic laptops (macOS, Windows and Chromebook)
- [x] Chrome extension that inserts notes into web EMRs
- [ ] License keys and seat management

## 🧑‍💻 Development

See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md). **Never include real patient data in issues, commits or test fixtures.**

## 🔐 Security

Please report vulnerabilities privately as described in [SECURITY.md](SECURITY.md).

## 📄 License

Proprietary. Copyright © 2026 QuillBird. All rights reserved. See [LICENSE](LICENSE); customers use QuillBird under the [End User License Agreement](legal/EULA.md). Bundled open-source components keep their own licenses: see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). QuillBird is an independent product and is not affiliated with any other scribe product.
