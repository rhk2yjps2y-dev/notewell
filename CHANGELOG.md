# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-12-12

### Added
- Browser recording with consent gate, pause/resume and timer; audio file upload; transcript pasting.
- Transcription with local faster-whisper or any OpenAI-compatible `/v1/audio/transcriptions` server.
- Note generation with Claude or a local Ollama model.
- Templates: SOAP, History & Physical, Progress, Therapy (DAP) and Patient visit summary.
- Visit history in SQLite with automatic retention purging.
- Optional bearer-token protection.
- Docker image, Compose file with an Ollama profile, and CI/CodeQL/release workflows.
