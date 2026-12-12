# PyInstaller spec for the QuillBird desktop app.
#   pip install '.[local,desktop]' pyinstaller
#   python packaging/fetch_model.py          # optional: bundle the Whisper model
#   pyinstaller packaging/quillbird.spec --noconfirm
# Output: dist/QuillBird.app (macOS) or dist/QuillBird/ (Windows, Linux).
# ruff: noqa
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

HERE = Path(SPECPATH)
ROOT = HERE.parent
VERSION = __import__("quillbird").__version__

datas, binaries, hiddenimports = [], [], []
for pkg in ("quillbird", "faster_whisper", "ctranslate2", "tokenizers", "onnxruntime", "av"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h
hiddenimports += collect_submodules("uvicorn") + collect_submodules("keyring.backends")

model = HERE / "build" / "models" / "whisper-base.en"
if (model / "model.bin").exists():
    datas.append((str(model), "models/whisper-base.en"))
datas.append((str(ROOT / "LICENSE"), "."))
notices = HERE / "build" / "THIRD_PARTY_NOTICES.md"  # generated for this build's dependencies
datas.append((str(notices if notices.exists() else ROOT / "THIRD_PARTY_NOTICES.md"), "."))
licenses = HERE / "build" / "THIRD_PARTY_LICENSES.txt"
if licenses.exists():
    datas.append((str(licenses), "."))

a = Analysis(
    [str(HERE / "launch.py")],
    pathex=[str(ROOT / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["pytest", "mypy", "ruff", "IPython", "matplotlib"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="QuillBird",
    console=False,  # windowed app: no terminal window
    icon=str(HERE / "icons" / ("QuillBird.icns" if sys.platform == "darwin" else "QuillBird.ico")),
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="QuillBird")

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="QuillBird.app",
        icon=str(HERE / "icons" / "QuillBird.icns"),
        bundle_identifier="io.github.quillbird.desktop",
        version=VERSION,
        info_plist={
            "CFBundleDisplayName": "QuillBird",
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "LSMinimumSystemVersion": "12.0",
            "NSHighResolutionCapable": True,
            "NSHumanReadableCopyright": "Copyright © 2026 QuillBird. All rights reserved.",
        },
    )
