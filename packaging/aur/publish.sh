#!/usr/bin/env bash
# SPDX-License-Identifier: 0BSD
set -euo pipefail
export LC_ALL=C

here="$(cd -- "$(dirname -- "$0")" && pwd)"
variant="${1:-both}"
case "$variant" in
  bin|git|both) ;;
  *) echo 'Usage: publish.sh [bin|git|both] [--publish]' >&2; exit 2 ;;
esac
if (( $# > 2 )) || [[ -n ${2:-} && $2 != --publish ]]; then
  echo 'Expected --publish as the second argument' >&2
  exit 2
fi

# Keep the private key out of all subprocesses, including makepkg.
key="${AUR_SSH_PRIVATE_KEY:-}"
unset AUR_SSH_PRIVATE_KEY
if [[ ${2:-} != --publish ]]; then
  exec python3 "$here/prepare.py" "$variant"
fi

scratch="$(mktemp -d)"
trap 'rm -rf -- "$scratch"' EXIT
prepare=(python3 "$here/prepare.py" "$variant" --output "$scratch/recipes")
if [[ ${GITHUB_ACTIONS:-} == true ]]; then
  : "${key:?Configure AUR_SSH_PRIVATE_KEY in the aur environment}"
  prepare+=(--recheck)
fi
"${prepare[@]}"

# Use only the Ed25519 public host key published by aur.archlinux.org.
printf -v GIT_SSH_COMMAND 'ssh -F /dev/null -o UserKnownHostsFile=%q -o GlobalKnownHostsFile=/dev/null -o StrictHostKeyChecking=yes -o BatchMode=yes -o ConnectTimeout=15' \
  "$here/known_hosts"
if [[ -n $key ]]; then
  (umask 077 && printf '%s\n' "$key" > "$scratch/key")
  unset key
  printf -v identity ' -i %q -o IdentitiesOnly=yes' "$scratch/key"
  GIT_SSH_COMMAND+="$identity"
fi
export GIT_SSH_COMMAND

field() {
  awk -v field="$1" '$1 == field && $2 == "=" {print $3; exit}' "$2"
}

publish() {
  local name="gentle-shell-gpui-$1"
  local repo="$scratch/$name" source="$scratch/recipes/$name"
  local version revision old_version old_revision
  version="$(field pkgver "$source/.SRCINFO")"
  revision="$(field pkgrel "$source/.SRCINFO")"
  [[ "$(field pkgbase "$source/.SRCINFO")" == "$name" && -n $version && $revision =~ ^[0-9]+$ ]]

  # Never check out, source or run a recipe from the destination repository.
  git clone --no-checkout -- "ssh://aur@aur.archlinux.org/$name.git" "$repo"
  if git -C "$repo" rev-parse --verify --quiet HEAD >/dev/null; then
    git -C "$repo" read-tree HEAD
    git -C "$repo" show HEAD:.SRCINFO > "$repo/previous"
    old_version="$(field pkgver "$repo/previous")"
    old_revision="$(field pkgrel "$repo/previous")"
    if [[ "$(field pkgbase "$repo/previous")" != "$name" || -z $old_version || ! $old_revision =~ ^[0-9]+$ ]]; then
      echo "Invalid published metadata for $name" >&2
      return 1
    fi
    if [[ $1 == bin && $version == "$old_version" ]] &&
       [[ "$(field sha256sums "$repo/previous")" != "$(field sha256sums "$source/.SRCINFO")" ]]; then
      echo "Refusing a different checksum for $name $version" >&2
      return 1
    fi
    if ! printf '%s\n' "$old_version-$old_revision" "$version-$revision" | sort -V -C; then
      echo "Refusing to downgrade $name" >&2
      return 1
    fi
  fi

  install -m644 -t "$repo" "$source"/{PKGBUILD,.SRCINFO,LICENSE,LICENSE.gpui,REUSE.toml}
  git -C "$repo" add -f -- PKGBUILD .SRCINFO LICENSE LICENSE.gpui REUSE.toml
  if git -C "$repo" diff --cached --quiet; then
    echo "$name is already current."
    return
  fi
  if [[ $version-$revision == "${old_version:-}-${old_revision:-}" ]]; then
    echo "Recipe changed for $name. Increment pkgrel before publishing." >&2
    return 1
  fi
  git -C "$repo" commit -m "$name $version-$revision"
  git -C "$repo" push origin HEAD:master
}

if [[ $variant == both ]]; then
  publish bin
  publish git
else
  publish "$variant"
fi
