"""End-to-end check of a packaged QuillBird desktop app (used by the desktop build).

Starts the app headless with no internet access, creates the administrator with the setup code,
and transcribes a fictional sample visit with the bundled Whisper model.

    python packaging/test/e2e.py path/to/QuillBird-executable
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

exe = sys.argv[1]
data = tempfile.mkdtemp(prefix="qb-e2e-")
port = 47399
env = dict(
    os.environ,
    QUILLBIRD_DATA_DIR=data,
    QUILLBIRD_PORT=str(port),
    HF_HUB_OFFLINE="1",
    HTTPS_PROXY="http://127.0.0.1:9",
    HTTP_PROXY="http://127.0.0.1:9",
)
log = Path(data) / "logs" / "quillbird.log"
proc = subprocess.Popen([exe, "--headless", "--no-browser", "--port", str(port)], env=env)  # noqa: S603
base = f"http://127.0.0.1:{port}"
try:
    for _ in range(120):
        try:
            if httpx.get(base + "/api/health", timeout=1).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.5)
    else:
        print(log.read_text() if log.exists() else "no log")
        sys.exit("server didn't start")
    code = re.search(r"setup code:\s+([A-Z2-9-]{14})", log.read_text())
    assert code, "setup code not found in log"
    c = httpx.Client(base_url=base, timeout=300, trust_env=False)
    r = c.post(
        "/api/auth/setup",
        json={
            "setup_code": code.group(1),
            "username": "admin",
            "password": "violet-harbor-lantern-42",
        },
    )
    assert r.status_code == 200, r.text
    v = c.post("/api/visits", json={"label": "E2E"}).json()
    audio = Path(__file__).with_name("visit.webm").read_bytes()
    t = time.time()
    r = c.post(
        f"/api/visits/{v['id']}/transcribe", files={"audio": ("visit.webm", audio, "audio/webm")}
    )
    assert r.status_code == 200, r.text
    text = r.json()["transcript"]
    print(f"Transcribed in {time.time() - t:.1f}s: {text[:160]}…")
    assert "throat" in text.lower(), text
    print("e2e: ok")
finally:
    proc.terminate()
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()
