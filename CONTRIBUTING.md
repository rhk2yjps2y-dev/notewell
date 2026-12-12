# Contributing to Quillbird

Thanks for helping build an open, trustworthy medical scribe! 🎉

## Ground rules

- **Never commit, paste or upload real patient data.** This covers code, tests, fixtures, issues, PRs, screenshots and audio. Use fictional patients only.
- Be kind. Everyone here follows the [Code of Conduct](CODE_OF_CONDUCT.md).
- Report security issues privately ([SECURITY.md](SECURITY.md)), not in public issues.

## Getting started

```bash
git clone https://github.com/rhk2yjps2y-dev/quillbird.git && cd quillbird
python -m venv .venv && source .venv/bin/activate
make install        # editable install + dev tools + pre-commit hooks
make dev            # http://127.0.0.1:8000 with auto-reload
make check          # lint, type-check and test: run this before pushing
```

To work without a microphone or API keys, set `QUILLBIRD_TRANSCRIBER=none` and `QUILLBIRD_LLM_PROVIDER=ollama`, or just run the tests, which use fake providers.

## Good first contributions

- 📝 **New note templates** in [`src/quillbird/templates.py`](src/quillbird/templates.py), such as physical therapy, dental, pediatrics or ED notes. Add a test that the template ID is listed.
- 🌍 Accessibility and UI polish in [`src/quillbird/static`](src/quillbird/static) (no build step, no frameworks).
- 🔌 New transcription or LLM backends: implement the small `Transcriber` / `NoteGenerator` protocol.

Browse [`good first issue`](https://github.com/rhk2yjps2y-dev/quillbird/labels/good%20first%20issue) for more.

## Pull requests

1. Fork the repo and create a branch: `git checkout -b feat/pt-template`.
2. Keep PRs focused; open an issue first for larger changes.
3. Make sure `make check` passes; CI runs the same checks on Python 3.11–3.13.
4. Use a clear title. We like [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`), though they're not required.
5. Fill in the PR template.

## Releasing (maintainers)

1. Update `CHANGELOG.md` and the version in `pyproject.toml` and `src/quillbird/__init__.py`.
2. Tag the release: `git tag v0.2.0 && git push --tags`, or draft a release with a new `v0.2.0` tag on GitHub.
3. GitHub Actions creates the release with generated notes and publishes `ghcr.io/rhk2yjps2y-dev/quillbird:0.2.0`.
