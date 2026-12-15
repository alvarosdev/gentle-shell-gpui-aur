#!/usr/bin/env bash
# SPDX-License-Identifier: 0BSD
# Run inside a disposable Arch container with a read-only recipe and no secrets.
set -euo pipefail
if (( EUID == 0 )); then
  mapfile -t deps < <(awk '$1 == "depends" || $1 == "makedepends" {print $3}' /recipe/.SRCINFO)
  pacman -Syu --needed --noconfirm base-devel desktop-file-utils namcap python-pillow "${deps[@]}"
  useradd --create-home builder
  exec runuser -u builder -- bash "$0"
fi

cd "$HOME"
cp /recipe/{PKGBUILD,LICENSE.gpui} .
# Keep the Rust build within hosted runner disk and memory limits.
echo 'OPTIONS+=(!debug)' > .makepkg.conf
export CARGO_BUILD_JOBS=4
makepkg --cleanbuild --noconfirm
mapfile -t packages < <(makepkg --packagelist)
mkdir payload
bsdtar -xf "${packages[0]}" -C payload
for binary in payload/usr/bin/{gentle-shell-gpui,gentle-shell-server}; do
  test -x "$binary"
  readelf --file-header --program-headers "$binary" > /dev/null
done
desktop-file-validate payload/usr/share/applications/gentle-shell-gpui.desktop
python - <<'PY'
from PIL import Image

with Image.open("payload/usr/share/icons/hicolor/512x512/apps/gentle-shell-gpui.png") as icon:
    if icon.format != "PNG" or icon.size != (512, 512):
        raise SystemExit("Unexpected application icon")
    icon.load()
PY
namcap PKGBUILD "${packages[0]}" 2>&1 | tee namcap.log
if grep -Eq " E: |^Error:" namcap.log; then exit 1; fi
