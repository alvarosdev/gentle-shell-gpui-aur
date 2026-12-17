#!/usr/bin/env bash
# SPDX-License-Identifier: 0BSD
set -euo pipefail
export LC_ALL=C

here="$(cd -- "$(dirname -- "$0")" && pwd)"
variant="${1:-both}"
case "$variant" in
  bin|git|both) ;;
  *) echo 'Usage: publish.sh [bin|git|both] [--check|--publish]' >&2; exit 2 ;;
esac
mode="${2:-}"
if (( $# > 2 )) || [[ -n $mode && $mode != --publish && $mode != --check ]]; then
  echo 'Expected --check or --publish as the second argument' >&2
  exit 2
fi

# Keep the private key out of all subprocesses, including makepkg.
key="${AUR_SSH_PRIVATE_KEY:-}"
unset AUR_SSH_PRIVATE_KEY
if [[ -z $mode ]]; then
  exec python3 "$here/prepare.py" "$variant"
fi

scratch="$(mktemp -d)"
trap 'rm -rf -- "$scratch"' EXIT
recipes="$scratch/recipes"
if [[ $mode == --check && ${GITHUB_ACTIONS:-} == true ]]; then
  recipes="$here/../../out"
else
  prepare=(python3 "$here/prepare.py" "$variant" --output "$recipes")
  if [[ ${GITHUB_ACTIONS:-} == true ]]; then
    : "${key:?Configure AUR_SSH_PRIVATE_KEY in the aur environment}"
    prepare+=(--recheck)
  fi
  "${prepare[@]}"
fi

remote='https://aur.archlinux.org'
if [[ $mode == --publish ]]; then
  remote='ssh://aur@aur.archlinux.org'
  # Use only the Ed25519 public host key published by aur.archlinux.org.
  printf -v GIT_SSH_COMMAND 'ssh -F /dev/null -o UserKnownHostsFile=%q -o GlobalKnownHostsFile=/dev/null -o StrictHostKeyChecking=yes -o BatchMode=yes -o ConnectTimeout=15' \
    "$here/known_hosts"
  if [[ -n $key ]]; then
    (umask 077 && printf '%s\n' "$key" > "$scratch/key")
    printf -v identity ' -i %q -o IdentitiesOnly=yes' "$scratch/key"
    GIT_SSH_COMMAND+="$identity"
  fi
  export GIT_SSH_COMMAND
fi
unset key

report() {
  printf '%s\n' "$1"
  if [[ -n ${GITHUB_STEP_SUMMARY:-} ]]; then
    printf -- '- %s\n' "$1" >> "$GITHUB_STEP_SUMMARY"
  fi
}

field() {
  awk -v field="$1" '$1 == field && $2 == "=" {print $3; exit}' "$2"
}

compare_versions() {
  if command -v vercmp >/dev/null; then
    vercmp "$1" "$2"
  else
    docker run --rm --network=none --cap-drop=ALL --security-opt=no-new-privileges \
      --user=65534:65534 "$(<"$here/arch-image")" vercmp "$1" "$2"
  fi
}

pending=()
stage_package() {
  local name="gentle-shell-gpui-$1"
  local repo="$scratch/$name" source="$recipes/$name"
  local version revision old_version old_revision epoch old_epoch
  local generated published=unpublished comparison=-1 conflict='' diff_status refs
  local checksum old_checksum
  version="$(field pkgver "$source/.SRCINFO")" || return 1
  revision="$(field pkgrel "$source/.SRCINFO")" || return 1
  epoch="$(field epoch "$source/.SRCINFO")" || return 1
  if [[ "$(field pkgbase "$source/.SRCINFO")" != "$name" || -z $version ||
        ! $revision =~ ^[0-9]+$ || ! ${epoch:-0} =~ ^[0-9]+$ ]]; then
    echo "Invalid generated metadata for $name" >&2
    return 1
  fi
  generated="${epoch:+$epoch:}$version-$revision"
  if [[ $1 == bin ]]; then
    checksum="$(field sha256sums "$source/.SRCINFO")" || return 1
    if [[ ! $checksum =~ ^[0-9a-f]{64}$ ]]; then
      echo "Invalid generated checksum for $name" >&2
      return 1
    fi
  fi

  # Never check out, source or run a recipe from the destination repository.
  GIT_TERMINAL_PROMPT=0 git clone --no-checkout -- "$remote/$name.git" "$repo" || return 1
  if git -C "$repo" rev-parse --verify --quiet HEAD >/dev/null; then
    git -C "$repo" read-tree HEAD || return 1
    git -C "$repo" show HEAD:.SRCINFO > "$repo/previous" || return 1
    old_version="$(field pkgver "$repo/previous")" || return 1
    old_revision="$(field pkgrel "$repo/previous")" || return 1
    old_epoch="$(field epoch "$repo/previous")" || return 1
    if [[ "$(field pkgbase "$repo/previous")" != "$name" || -z $old_version ||
          ! $old_revision =~ ^[0-9]+$ || ! ${old_epoch:-0} =~ ^[0-9]+$ ]]; then
      echo "Invalid published metadata for $name" >&2
      return 1
    fi
    published="${old_epoch:+$old_epoch:}$old_version-$old_revision"
    if [[ $1 == bin ]]; then
      old_checksum="$(field sha256sums "$repo/previous")" || return 1
      if [[ ! $old_checksum =~ ^[0-9a-f]{64}$ ]]; then
        echo "Invalid published checksum for $name" >&2
        return 1
      fi
      if [[ $version == "$old_version" && $old_checksum != "$checksum" ]]; then
        conflict="Refusing a different checksum for $name $version"
      fi
    fi
    comparison="$(compare_versions "${old_epoch:-0}:$old_version-$old_revision" "${epoch:-0}:$version-$revision")" || return 1
    case "$comparison" in
      -1|0) ;;
      1) conflict="${conflict:-Refusing to downgrade $name}" ;;
      *) echo "Invalid version comparison for $name" >&2; return 1 ;;
    esac
  else
    refs="$(git -C "$repo" for-each-ref --count=1 --format='%(refname)')" || return 1
    if [[ -n $refs || $mode == --check ]]; then
      echo "Published HEAD unavailable for $name" >&2
      return 1
    fi
  fi

  install -m644 -t "$repo" "$source"/{PKGBUILD,.SRCINFO,LICENSE,LICENSE.gpui,REUSE.toml} || return 1
  git -C "$repo" add -f -- PKGBUILD .SRCINFO LICENSE LICENSE.gpui REUSE.toml || return 1
  diff_status=0
  git -C "$repo" diff --cached --quiet || diff_status=$?
  if (( diff_status > 1 )); then
    return 1
  fi
  if (( diff_status == 0 )); then
    report "$name — unchanged ($published)"
    return
  fi
  if [[ $mode == --check ]]; then
    git -C "$repo" --no-pager diff --cached --no-ext-diff --no-textconv || return 1
  fi
  if [[ $comparison == 0 && -z $conflict ]]; then
    conflict="Recipe changed for $name. Increment pkgrel before publishing."
  fi
  if [[ -n $conflict ]]; then
    report "$name — conflict ($published → $generated). $conflict" || return 1
    return 2
  fi
  if [[ $mode == --check ]]; then
    report "$name — pending upgrade ($published → $generated)"
    return
  fi
  git -C "$repo" commit -m "$name $generated" || return 1
  pending+=("$repo")
}

variants=("$variant")
if [[ $variant == both ]]; then
  variants=(bin git)
fi
failed=0
for package in "${variants[@]}"; do
  status=0
  stage_package "$package" || status=$?
  if (( status != 0 )); then
    failed=1
    if (( status != 2 )); then
      report "gentle-shell-gpui-$package — ${mode#--} failed during preflight"
    fi
  fi
done
(( failed == 0 )) || exit 1

# Validate every destination before the first push. A network failure may still
# leave a partial publication, so unchanged repositories are skipped on retry.
for repo in "${pending[@]}"; do
  if git -C "$repo" push origin HEAD:master; then
    report "Published $(git -C "$repo" log -1 --format=%s)"
  else
    report "${repo##*/} — push failed"
    exit 1
  fi
done
