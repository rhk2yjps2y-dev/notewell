"""Entry point for the packaged QuillBird desktop app (PyInstaller)."""

import multiprocessing

from quillbird.desktop import main

if __name__ == "__main__":
    multiprocessing.freeze_support()  # needed on Windows for frozen apps
    main()
