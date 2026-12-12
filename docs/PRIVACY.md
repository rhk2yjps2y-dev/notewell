# Privacy & data handling

Notewell is designed so you control where patient data goes. Here is exactly what happens to it.

## Where data lives

| Data | Where | How long |
|---|---|---|
| Audio recordings | Sent to the transcriber, then discarded. Notewell **never writes audio to its database**; local Whisper uses a temp file that is deleted immediately. | Seconds |
| Transcripts and notes | `NOTEWELL_DATA_DIR/notewell.db` (SQLite) | Until you delete the visit, or `NOTEWELL_RETENTION_DAYS` passes |
| Whisper models | `NOTEWELL_DATA_DIR/models` | Until removed |

Notewell has **no telemetry, analytics or phone-home**.

## What leaves your machine

| Configuration | Audio leaves? | Transcript leaves? |
|---|---|---|
| `whisper-local` + `ollama` | No | No (assuming Ollama runs on your network) |
| `whisper-local` + `anthropic` | No | Yes, to Anthropic's API |
| `openai-compatible` STT | Yes, to the server you configure | Depends on the LLM setting |

If you send PHI to any third party, you need a Business Associate Agreement (US) or the equivalent data-processing agreement for your jurisdiction. Check the provider's current terms.

## Recommendations

- Get, and document, patient consent before recording. The UI requires a consent checkbox for every recording.
- Use visit labels that aren't full patient names, such as initials and room numbers.
- Turn on full-disk encryption on the host.
- Set `NOTEWELL_API_TOKEN` and use HTTPS whenever the server is reachable from other devices.
