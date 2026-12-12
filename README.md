<div align="center">

# 🩺 QuillBird

**The open-source, self-hostable AI medical scribe.**
Record a visit → transcribe it → get a draft clinical note you can review, edit and paste into your EHR.

**[Website](https://quillbird.github.io/)** · **[Install](#-quick-start)** · **[Contribute](CONTRIBUTING.md)**

[![CI](https://github.com/rhk2yjps2y-dev/quillbird/actions/workflows/ci.yml/badge.svg)](https://github.com/rhk2yjps2y-dev/quillbird/actions/workflows/ci.yml)
[![CodeQL](https://github.com/rhk2yjps2y-dev/quillbird/actions/workflows/codeql.yml/badge.svg)](https://github.com/rhk2yjps2y-dev/quillbird/actions/workflows/codeql.yml)
[![Docker](https://github.com/rhk2yjps2y-dev/quillbird/actions/workflows/docker.yml/badge.svg)](https://github.com/rhk2yjps2y-dev/quillbird/pkgs/container/quillbird)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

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
- 📝 **Five note templates:** SOAP, H&P, Progress, Therapy (DAP) and a plain-language Patient Summary. You can also add your own.
- 🔒 **Fully local mode:** [faster-whisper](https://github.com/SYSTRAN/faster-whisper) for speech-to-text and [Ollama](https://ollama.com) for notes. No audio or text leaves your machine.
- ☁️ **Cloud mode:** [Claude](https://www.anthropic.com/claude) for high-quality notes. It's one environment variable to switch.
- ✏️ **Review and edit:** transcript and note side by side, autosave, regenerate with extra instructions, and copy the whole note or one section at a time.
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
- [ ] Desktop app packaging

Have an idea? [Open a feature request](https://github.com/rhk2yjps2y-dev/quillbird/issues/new/choose).

## 🤝 Contributing

Contributions are very welcome, and new note templates are a great first PR. Read [CONTRIBUTING.md](CONTRIBUTING.md) and our [Code of Conduct](CODE_OF_CONDUCT.md) to get started. **Never include real patient data in issues, PRs or test fixtures.**

## 🔐 Security

Please report vulnerabilities privately as described in [SECURITY.md](SECURITY.md).

## 📄 License

[Apache 2.0](LICENSE). The bundled [Figtree](https://github.com/erikdkennedy/figtree) font is under the SIL Open Font License ([OFL.txt](src/quillbird/static/fonts/OFL.txt)). QuillBird is an independent project and is not affiliated with any commercial scribe product.
