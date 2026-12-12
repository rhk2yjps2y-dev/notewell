"""Package the Chrome extension for the Chrome Web Store.

    python tools/build_extension.py [--check]

Writes dist/quillbird-chrome-extension-VERSION.zip. The manifest's version must match QuillBird's
(src/quillbird/__init__.py); --check only verifies that and the manifest, without writing.
"""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXT = ROOT / "apps" / "chrome-extension"
sys.path.insert(0, str(ROOT / "src"))

from quillbird import __version__  # noqa: E402


def files() -> list[Path]:
    return sorted(
        p
        for p in EXT.rglob("*")
        if p.is_file()
        and "test" not in p.relative_to(EXT).parts
        and "node_modules" not in p.parts
        and p.name != ".DS_Store"
    )


def check() -> dict:
    manifest = json.loads((EXT / "manifest.json").read_text())
    problems = []
    if manifest["version"] != __version__:
        problems.append(f"manifest version {manifest['version']} != QuillBird {__version__}")
    if manifest.get("manifest_version") != 3:
        problems.append("manifest_version must be 3")
    names = {p.relative_to(EXT).as_posix() for p in files()}
    refs = [
        manifest["background"]["service_worker"],
        manifest["side_panel"]["default_path"],
        *manifest["icons"].values(),
        *manifest["action"]["default_icon"].values(),
    ]
    problems += [f"missing file: {r}" for r in refs if r not in names]
    if any(h.startswith(("<all_urls>", "*://*/")) for h in manifest.get("host_permissions", [])):
        problems.append("host_permissions must stay limited to the QuillBird app")
    if problems:
        sys.exit("\n".join(problems))
    return manifest


def main() -> None:
    manifest = check()
    if "--check" in sys.argv:
        print(f"Chrome extension {manifest['version']}: ok")
        return
    out = ROOT / "dist" / f"quillbird-chrome-extension-{manifest['version']}.zip"
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files():
            z.write(p, p.relative_to(EXT).as_posix())
    print(f"Built {out.relative_to(ROOT)} ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
