"""A QuillBird server with stand-in transcription and note writing, for the extension test.

    python server.py PORT DATA_DIR
Prints the setup code, then serves until stopped.
"""

from __future__ import annotations

import sys

import uvicorn

from quillbird.config import Settings
from quillbird.main import create_app


class Transcriber:
    name = "test-stt"

    def transcribe(self, audio: bytes, filename: str) -> str:
        return "Right knee pain is 3 out of 10 today. We did 15 minutes of therapeutic exercise."


class Generator:
    name = "test-llm"

    def generate(self, user_prompt: str) -> str:
        return (
            "SUBJECTIVE\n- R knee pain 3/10.\n\nOBJECTIVE\n- INTERVENTIONS: therapeutic exercise, "
            "15 min.\n\nASSESSMENT\n- Improving.\n\nPLAN\n- Progress squats next visit."
        )


port, data = int(sys.argv[1]), sys.argv[2]
settings = Settings(data_dir=data, transcriber="none", port=port, _env_file=None)  # type: ignore[call-arg]
app = create_app(settings, transcriber=Transcriber(), generator=Generator())
print("SETUP", app.state.setup_state["setup_code"], flush=True)
uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
