"""Write THIRD_PARTY_NOTICES.md for the runtime dependencies of QuillBird.

Run inside the environment you ship (for example the desktop build):

    python tools/third_party_notices.py [--extra local] [--extra desktop] [--full out.txt]

Proprietary distribution of QuillBird must include these notices: the bundled open-source
components are licensed under their own terms (MIT, BSD, Apache 2.0, ...).
"""

from __future__ import annotations

import argparse
import contextlib
import re
from importlib import metadata
from pathlib import Path

ROOT = "quillbird"


def _name(req: str) -> str:
    return re.split(r"[\s;<>=!~\[(]", req, maxsplit=1)[0].lower().replace("_", "-")


def _deps(dist: metadata.Distribution, extras: set[str]) -> list[str]:
    out = []
    for req in dist.requires or []:
        marker = req.split(";", 1)[1] if ";" in req else ""
        m = re.search(r"extra\s*==\s*['\"]([^'\"]+)['\"]", marker)
        if m and m.group(1) not in extras:
            continue
        if "platform_system" in marker or "sys_platform" in marker or "python_version" in marker:
            # Keep platform-conditional deps only if installed.
            pass
        out.append(_name(req))
    return out


def walk(extras: set[str]) -> dict[str, metadata.Distribution]:
    seen: dict[str, metadata.Distribution] = {}
    stack = [(ROOT, extras)]
    while stack:
        name, ex = stack.pop()
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue
        key = dist.metadata["Name"].lower().replace("_", "-")
        if key in seen:
            continue
        seen[key] = dist
        for dep in _deps(dist, ex):
            stack.append((dep, set()))
    seen.pop(ROOT, None)
    return seen


def license_of(dist: metadata.Distribution) -> str:
    md = dist.metadata
    expr = md.get("License-Expression")
    if expr:
        return expr
    classifiers = [
        c.split("::")[-1].strip()
        for c in md.get_all("Classifier") or []
        if c.startswith("License ::")
    ]
    if classifiers:
        return ", ".join(classifiers)
    lic = (md.get("License") or "").strip().splitlines()
    return lic[0][:80] if lic else "See package"


def license_texts(dist: metadata.Distribution) -> list[tuple[str, str]]:
    texts = []
    for f in dist.files or []:
        p = str(f)
        if re.search(r"(LICEN[CS]E|COPYING|NOTICE)", Path(p).name, re.I) and ".dist-info" in p:
            with contextlib.suppress(OSError):
                texts.append((Path(p).name, Path(dist.locate_file(f)).read_text(errors="replace")))
    return texts


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--extra", action="append", default=[])
    ap.add_argument("--out", default="THIRD_PARTY_NOTICES.md")
    ap.add_argument("--full", help="Also write full license texts to this file.")
    args = ap.parse_args()
    dists = walk(set(args.extra))
    lines = [
        "# Third-party notices",
        "",
        "QuillBird is proprietary software. It includes the open-source components below, each",
        "licensed under its own terms. Those terms apply to the component only.",
        "",
        "| Component | Version | License |",
        "|---|---|---|",
    ]
    for key in sorted(dists):
        d = dists[key]
        lines.append(f"| {d.metadata['Name']} | {d.version} | {license_of(d)} |")
    lines += [
        "",
        "Also included: the Figtree font (SIL Open Font License 1.1,",
        "`src/quillbird/static/fonts/OFL.txt`).",
        "PyAV (`av`) bundles FFmpeg libraries licensed under the GNU LGPL 2.1 or later. They are",
        "dynamically linked and unmodified; their source is available from https://ffmpeg.org and",
        "https://github.com/PyAV-Org/pyav-ffmpeg, and you may replace them with your own build.",
        "The desktop app may bundle an OpenAI Whisper model converted for faster-whisper",
        "(MIT License).",
        "",
        "Full license texts ship with the desktop app in `THIRD_PARTY_LICENSES.txt`.",
        "",
    ]
    Path(args.out).write_text("\n".join(lines))
    if args.full:
        parts = []
        for key in sorted(dists):
            d = dists[key]
            for fname, text in license_texts(d):
                bar = "=" * 78
                parts.append(f"{bar}\n{d.metadata['Name']} {d.version} ({fname})\n{bar}\n{text}\n")
        Path(args.full).write_text("\n".join(parts))
    print(f"{len(dists)} components")


if __name__ == "__main__":
    main()
