#!/usr/bin/env bash
# SPDX-License-Identifier: 0BSD
# Run inside a disposable Arch container with a read-only recipe and no secrets.
set -euo pipefail
if (( EUID == 0 )); then
  mapfile -t deps < <(awk '$1 == "depends" || $1 == "makedepends" {print $3}' /recipe/.SRCINFO)
  pacman -Syu --needed --noconfirm base-devel desktop-file-utils namcap python-pillow "${deps[@]}"
  if [[ -d /cargo-cache ]]; then
    # Match the hosted runner so it can save the files after the container exits.
    useradd --create-home --uid "$(stat -c %u /cargo-cache)" builder
  else
    useradd --create-home builder
  fi
  if [[ ${1:-} == --setup ]]; then
    exit 0
  fi
  exec runuser -u builder -- bash "$0" "$@"
fi

cd "$HOME"
if [[ -d /cargo-cache ]]; then
  export CARGO_HOME=/cargo-cache/home
  export CARGO_BUILD_BUILD_DIR=/cargo-cache/build
fi
cp /recipe/{PKGBUILD,LICENSE.gpui} .
if grep -Fxq 'pkgbase = gentle-shell-gpui-git' /recipe/.SRCINFO; then
  if [[ ! ${1:-} =~ ^[0-9a-f]{40}$ ]] || ! grep -Eq '^source=\(".*#branch=main"' PKGBUILD; then
    echo "Cannot pin the development build to the verified commit" >&2
    exit 1
  fi
  # Pin only this build's copy. The artifact and AUR recipe still track main.
  sed -i "/^source=/s/#branch=main\"/#commit=$1\"/" PKGBUILD
  if [[ ${2:-build} == prepare ]]; then
    makepkg --cleanbuild --noconfirm --nobuild
    checkout=src/gentle-shell-gpui
    desktop-file-validate "$checkout/packaging/linux/gentle-shell-gpui.desktop"
    test -s "$checkout/packaging/icons/icon-512.png"
    exit 0
  fi
fi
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
