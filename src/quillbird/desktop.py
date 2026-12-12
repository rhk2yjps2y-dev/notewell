"""QuillBird desktop app: runs QuillBird privately on this computer.

Starts the server on 127.0.0.1 only (nothing on the network can reach it), keeps data in the
user's application-data folder, stores the encryption key in the operating system's keychain
(macOS Keychain or Windows Credential Manager), opens QuillBird in the default browser and shows
a small window to reopen or quit it.

Run with ``quillbird-desktop`` (or the packaged app). ``--headless`` skips the window.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import logging
import logging.handlers
import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import Any

import httpx

APP_NAME = "QuillBird"
DEFAULT_PORT = 47321  # fixed, so bookmarks and the installed web app keep working
KEYCHAIN_SERVICE = "QuillBird"
KEYCHAIN_ACCOUNT = "encryption-key"

log = logging.getLogger("quillbird")


# ---------- Locations ----------


def data_dir() -> Path:
    override = os.environ.get("QUILLBIRD_DATA_DIR")
    if override:
        return Path(override)
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / APP_NAME
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "quillbird"


def resource_dir() -> Path:
    """Where bundled files live (PyInstaller unpacks them to sys._MEIPASS)."""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def bundled_whisper_model() -> Path | None:
    for base in (resource_dir(), resource_dir().parent / "Resources"):
        candidate = base / "models" / "whisper-base.en"
        if (candidate / "model.bin").exists():
            return candidate
    return None


# ---------- Encryption key ----------


def load_or_create_key(folder: Path) -> str | None:
    """Return the base64 master key from the OS keychain, creating it on first run.

    Returns None if no keychain is available; QuillBird then keeps the key in a file in the
    data folder (readable only by this user), as the server version does.
    """
    try:
        import keyring
        from keyring.errors import KeyringError
    except ImportError:
        return None
    try:
        existing = keyring.get_password(KEYCHAIN_SERVICE, KEYCHAIN_ACCOUNT)
        if existing:
            return existing
        if (folder / "secret.key").exists() or (folder / "quillbird.db").exists():
            # Data created before the keychain was used: keep using its key file.
            return None
        key = base64.b64encode(os.urandom(32)).decode()
        keyring.set_password(KEYCHAIN_SERVICE, KEYCHAIN_ACCOUNT, key)
        if keyring.get_password(KEYCHAIN_SERVICE, KEYCHAIN_ACCOUNT) != key:
            return None
        return key
    except (KeyringError, RuntimeError, OSError) as e:
        log.warning("Keychain unavailable (%s); using a key file in the data folder.", e)
        return None


# ---------- Logging ----------


def setup_logging(folder: Path) -> Path:
    logs = folder / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    path = logs / "quillbird.log"
    handler = logging.handlers.RotatingFileHandler(path, maxBytes=2_000_000, backupCount=3)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    if sys.stderr is not None:
        root.addHandler(logging.StreamHandler())
    # A windowed app has no console: give libraries that print somewhere harmless to write.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")  # noqa: SIM115
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")  # noqa: SIM115
    return path


# ---------- Server ----------


def port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def is_quillbird(port: int) -> bool:
    try:
        return httpx.get(f"http://127.0.0.1:{port}/api/health", timeout=2).json() == {
            "status": "ok"
        }
    except (httpx.HTTPError, ValueError):
        return False


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class Server:
    def __init__(self, port: int, folder: Path) -> None:
        import uvicorn

        from .config import Settings
        from .main import create_app

        key = load_or_create_key(folder)
        overrides: dict[str, Any] = {
            "data_dir": folder,
            "host": "127.0.0.1",
            "port": port,
            "forwarded_allow_ips": "127.0.0.1",
        }
        if key:
            overrides["encryption_key"] = key
        model = bundled_whisper_model()
        if model and not os.environ.get("QUILLBIRD_WHISPER_MODEL"):
            overrides["whisper_model"] = str(model)
            os.environ.setdefault("HF_HUB_OFFLINE", "1")
        # Environment variables (QUILLBIRD_*) still apply for anything not set here;
        # a .env file in the working directory is ignored on purpose.
        self.settings = Settings(_env_file=None, **overrides)  # type: ignore[call-arg]
        self.app = create_app(self.settings)
        self.port = port
        config = uvicorn.Config(
            self.app,
            host="127.0.0.1",
            port=port,
            log_config=None,
            server_header=False,
            date_header=False,
        )
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(
            target=self._server.run, name="quillbird-server", daemon=True
        )

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/"

    @property
    def setup_code(self) -> str | None:
        return self.app.state.setup_state.get("setup_code")

    def start(self, timeout: float = 30) -> None:
        self._thread.start()
        deadline = time.monotonic() + timeout
        while not self._server.started:
            if not self._thread.is_alive() or time.monotonic() > deadline:
                raise RuntimeError("QuillBird's server didn't start. See the log file.")
            time.sleep(0.05)

    def stop(self) -> None:
        self._server.should_exit = True
        self._thread.join(timeout=10)


# ---------- Window ----------


def run_window(server: Server, log_path: Path) -> None:
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk(className=APP_NAME)  # window class, so launchers match it to the app
    root.title(APP_NAME)
    root.resizable(False, False)
    small = None
    with contextlib.suppress(tk.TclError):
        icon = tk.PhotoImage(
            file=str(Path(__file__).resolve().parent / "static/icons/icon-192.png")
        )
        root.iconphoto(True, icon)
        small = icon.subsample(3, 3)

    frame = ttk.Frame(root, padding=24)
    frame.grid()
    row = 0
    if small is not None:
        ttk.Label(frame, image=small).grid(row=row, column=0, columnspan=2, pady=(0, 8))
        row += 1
    ttk.Label(frame, text="QuillBird is running", font=("TkDefaultFont", 15, "bold")).grid(
        row=row, column=0, columnspan=2
    )
    row += 1
    ttk.Label(
        frame,
        text="Only this computer can open it. Closing this window stops QuillBird.",
        wraplength=320,
        justify="center",
    ).grid(row=row, column=0, columnspan=2, pady=(4, 14))
    row += 1

    setup = ttk.Frame(frame, padding=(0, 0, 0, 12))
    setup.grid(row=row, column=0, columnspan=2)
    row += 1
    code_var = tk.StringVar()
    ttk.Label(
        setup,
        text="First time? Create the administrator account with this setup code:",
        wraplength=320,
        justify="center",
    ).grid(row=0, column=0, columnspan=2)
    code = ttk.Entry(
        setup, textvariable=code_var, justify="center", width=18, font=("Courier", 16, "bold")
    )
    code.grid(row=1, column=0, pady=6)

    def copy_code() -> None:
        root.clipboard_clear()
        root.clipboard_append(code_var.get())

    ttk.Button(setup, text="Copy", command=copy_code).grid(row=1, column=1, padx=(6, 0))

    def open_app() -> None:
        webbrowser.open(server.url)

    ttk.Button(frame, text="Open QuillBird", command=open_app).grid(row=row, column=0, padx=4)

    def quit_app() -> None:
        root.destroy()

    ttk.Button(frame, text="Quit", command=quit_app).grid(row=row, column=1, padx=4)
    row += 1
    ttk.Label(
        frame, text=f"Log: {log_path}", foreground="#888", wraplength=320, font=("TkDefaultFont", 9)
    ).grid(row=row, column=0, columnspan=2, pady=(14, 0))

    def refresh() -> None:
        current = server.setup_code
        if current:
            code_var.set(current)
            setup.grid()
        else:
            setup.grid_remove()
        root.after(1000, refresh)

    refresh()
    root.protocol("WM_DELETE_WINDOW", quit_app)
    root.after(300, open_app)
    root.mainloop()


def window_available() -> bool:
    try:
        import tkinter  # noqa: F401
    except ImportError:
        return False
    return True


# ---------- Entry point ----------


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="quillbird-desktop", description=__doc__.split("\n")[0])
    parser.add_argument(
        "--port", type=int, default=int(os.environ.get("QUILLBIRD_PORT", DEFAULT_PORT))
    )
    parser.add_argument("--headless", action="store_true", help="No window; run until stopped.")
    parser.add_argument("--no-browser", action="store_true", help="Don't open the browser.")
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Start, check the server answers, then exit (used by the build).",
    )
    args = parser.parse_args(argv)

    folder = data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        folder.chmod(0o700)
    log_path = setup_logging(folder)

    port = args.port
    if port_in_use(port):
        if is_quillbird(port) and not args.smoke_test:
            log.info("QuillBird is already running; opening it.")
            if not args.no_browser:
                webbrowser.open(f"http://127.0.0.1:{port}/")
            return
        port = free_port()

    server = Server(port, folder)
    server.start()
    log.info("QuillBird is running at %s (data: %s)", server.url, folder)

    if args.smoke_test:
        try:
            r = httpx.get(server.url + "api/health", timeout=5)
            index = httpx.get(server.url, timeout=5)
            ok = r.json() == {"status": "ok"} and "QuillBird" in index.text
            print(
                "smoke test:",
                "ok" if ok else "FAILED",
                "| setup code pending:",
                bool(server.setup_code),
                "| whisper:",
                server.settings.whisper_model,
            )
        finally:
            server.stop()
        sys.exit(0 if ok else 1)

    if not args.headless and not window_available():
        log.warning("No window support on this system; QuillBird runs in the background.")
        args.headless = True

    if args.headless:
        if server.setup_code:
            print(f"Setup code: {server.setup_code}")
        print(f"QuillBird is running at {server.url}. Press Ctrl+C to stop.")
        if not args.no_browser:
            webbrowser.open(server.url)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
        finally:
            server.stop()
        return

    try:
        run_window(server, log_path)
    finally:
        server.stop()


if __name__ == "__main__":
    main()
