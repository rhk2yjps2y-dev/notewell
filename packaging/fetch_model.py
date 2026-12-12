"""Download the Whisper model bundled with the desktop app, so it transcribes offline.

python packaging/fetch_model.py [model]    # default: base.en
"""

import sys
from pathlib import Path

from huggingface_hub import snapshot_download

MODELS = {
    "base.en": "Systran/faster-whisper-base.en",
    "small.en": "Systran/faster-whisper-small.en",
}

name = sys.argv[1] if len(sys.argv) > 1 else "base.en"
target = Path(__file__).parent / "build" / "models" / "whisper-base.en"
target.mkdir(parents=True, exist_ok=True)
snapshot_download(
    MODELS[name],
    local_dir=target,
    allow_patterns=[
        "config.json",
        "model.bin",
        "tokenizer.json",
        "vocabulary.*",
        "preprocessor_config.json",
    ],
)
print(f"Downloaded {name} to {target}")
