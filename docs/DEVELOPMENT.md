# Developing QuillBird

Internal guide for people working on QuillBird. The code is proprietary and confidential: don't share it outside the team (see [LICENSE](../LICENSE)).

## Ground rules

- **Never commit, paste or upload real patient data.** This covers code, tests, fixtures, issues, PRs, screenshots and audio. Use fictional patients only.
- Report security issues privately ([SECURITY.md](../SECURITY.md)), not in public issues.

## Getting started

```bash
git clone https://github.com/rhk2yjps2y-dev/quillbird.git && cd quillbird
python -m venv .venv && source .venv/bin/activate
make install        # editable install + dev tools + pre-commit hooks
make dev            # http://127.0.0.1:8000 with auto-reload
make check          # lint, type-check and test: run this before pushing
```

To work without a microphone or API keys, set `QUILLBIRD_TRANSCRIBER=none` and `QUILLBIRD_LLM_PROVIDER=ollama`, or just run the tests, which use fake providers.

## Where things are

- 📝 **Note templates:** [`src/quillbird/templates.py`](../src/quillbird/templates.py) (keep `apps/ios/QuillBird/Models/NoteTemplates.swift` in sync).
- 🎨 **Web UI:** [`src/quillbird/static`](../src/quillbird/static) (no build step, no frameworks).
- 🔌 **Backends:** implement the small `Transcriber` / `NoteGenerator` protocol.
- 🖥️ **Desktop app:** [`src/quillbird/desktop.py`](../src/quillbird/desktop.py) and [`packaging/`](../packaging). See [DESKTOP.md](DESKTOP.md).
- 📱 **iOS app:** [`apps/ios`](../apps/ios).
- 🌐 **Website:** the public repo [Quillbird/quillbird.github.io](https://github.com/Quillbird/quillbird.github.io). Keep it free of source code.

## Changes

1. Create a branch: `git checkout -b feat/pt-template`.
2. Make sure `make check` passes; CI runs the same checks on Python 3.11–3.13.
3. Use a clear title. We like [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`).

## Releasing 

1. Update `CHANGELOG.md` and the version in `pyproject.toml` and `src/quillbird/__init__.py`.
2. Tag the release: `git tag v0.2.0 && git push --tags`, or draft a release with a new `v0.2.0` tag on GitHub.
3. GitHub Actions creates a private GitHub release and builds the desktop installers (see [DESKTOP.md](DESKTOP.md)).
