#!/usr/bin/env bash
# Packages the PyInstaller build (dist/QuillBird) as a .deb for Chromebooks (ChromeOS's Linux
# environment is Debian) and other Debian or Ubuntu computers.
#   packaging/linux/build_deb.sh VERSION [ARCH]     # ARCH: amd64 (default) or arm64
# Output: dist/quillbird_VERSION_ARCH.deb
set -euo pipefail
cd "$(dirname "$0")/../.."
version="$1"
arch="${2:-amd64}"
maintainer="${DEB_MAINTAINER:-QuillBird <support@example.com>}"
[ -x dist/QuillBird/QuillBird ] || { echo "Build the app first: pyinstaller packaging/quillbird.spec" >&2; exit 1; }

root="$(mktemp -d)"
trap 'rm -rf "$root"' EXIT
mkdir -p "$root/DEBIAN" "$root/opt" "$root/usr/bin" "$root/usr/share/applications" \
  "$root/usr/share/icons/hicolor/512x512/apps" "$root/usr/share/doc/quillbird"
cp -a dist/QuillBird "$root/opt/quillbird"
ln -s /opt/quillbird/QuillBird "$root/usr/bin/quillbird"
install -m 644 packaging/linux/quillbird.desktop "$root/usr/share/applications/quillbird.desktop"
install -m 644 packaging/icons/quillbird-512.png "$root/usr/share/icons/hicolor/512x512/apps/quillbird.png"
install -m 644 LICENSE "$root/usr/share/doc/quillbird/copyright"

cat > "$root/DEBIAN/control" <<CONTROL
Package: quillbird
Version: $version
Section: misc
Priority: optional
Architecture: $arch
Depends: libc6 (>= 2.35)
Recommends: xdg-utils
Installed-Size: $(du -sk "$root" | cut -f1)
Maintainer: $maintainer
Homepage: https://quillbird.github.io
Description: Private AI scribe for physical therapy clinics
 QuillBird records a therapy session, transcribes it on this computer and
 drafts the clinical note for the therapist to review. Patient data stays on
 this computer.
CONTROL

mkdir -p dist
out="dist/quillbird_${version}_${arch}.deb"
dpkg-deb --root-owner-group -Zxz --build "$root" "$out"
echo "Built $out"
