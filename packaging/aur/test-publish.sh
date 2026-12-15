#!/usr/bin/env bash
# SPDX-License-Identifier: 0BSD
# Exercise the actual publisher, including its second-run behavior, on local remotes.
set -euo pipefail
root="$(cd -- "$(dirname -- "$0")/../.." && pwd)"
cd "$root"
scratch="$(mktemp -d)"
trap 'rm -rf -- "$scratch"' EXIT

# Permit public HTTPS source reads and local Git pushes only. If rewriting fails,
# Git must reject the SSH transport, even on a workstation with a running agent.
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
export GIT_ALLOW_PROTOCOL=file:https
export GIT_CONFIG_COUNT=1
export GIT_CONFIG_KEY_0="url.file://$scratch/.insteadOf"
export GIT_CONFIG_VALUE_0=ssh://aur@aur.archlinux.org/
export GIT_AUTHOR_NAME='Local test' GIT_COMMITTER_NAME='Local test'
export GIT_AUTHOR_EMAIL=test@example.invalid GIT_COMMITTER_EMAIL=test@example.invalid
export AUR_SSH_PRIVATE_KEY=unused

for variant in bin git; do
  git init --bare --initial-branch=master "$scratch/gentle-shell-gpui-$variant.git"
done
packaging/aur/publish.sh both --publish
packaging/aur/publish.sh both --publish

for variant in bin git; do
  name="gentle-shell-gpui-$variant"
  repo="$scratch/$name.git"
  [[ "$(git -C "$repo" rev-list --count master)" == 1 ]]
  mkdir "$scratch/$name"
  git -C "$repo" archive master | tar -x -C "$scratch/$name"
  diff -ru "out/$name" "$scratch/$name"
done

# Make bin eligible for an upgrade and git different without a pkgrel bump.
# Neither remote may move when the second preflight fails.
for variant in bin git; do
  repo="$scratch/gentle-shell-gpui-$variant.git"
  work="$scratch/previous-$variant"
  git clone --quiet "$repo" "$work"
  if [[ $variant == bin ]]; then
    sed -i 's/pkgver = .*/pkgver = 0.0.0/' "$work/.SRCINFO"
  else
    echo '# previous recipe' >> "$work/PKGBUILD"
  fi
  git -C "$work" commit --quiet -am 'Set previous state'
  git -C "$work" push --quiet origin master
done

if packaging/aur/publish.sh both --publish > "$scratch/log" 2>&1; then
  echo "Expected the unchanged git revision to be rejected" >&2
  exit 1
fi
grep -F 'Recipe changed for gentle-shell-gpui-git. Increment pkgrel' "$scratch/log" || {
  cat "$scratch/log" >&2
  exit 1
}
for variant in bin git; do
  repo="$scratch/gentle-shell-gpui-$variant.git"
  [[ "$(git -C "$repo" rev-parse master)" == "$(git -C "$scratch/previous-$variant" rev-parse HEAD)" ]]
done

# A higher epoch wins even when the published pkgver is smaller.
work="$scratch/previous-git"
sed -i 's/pkgver = .*/pkgver = 0.0.0\n\tepoch = 1/' "$work/.SRCINFO"
git -C "$work" commit --quiet -am 'Set a higher published epoch'
git -C "$work" push --quiet origin master
if packaging/aur/publish.sh git --publish > "$scratch/log" 2>&1; then
  echo "Expected a downgrade across epochs to be rejected" >&2
  exit 1
fi
grep -F 'Refusing to downgrade gentle-shell-gpui-git' "$scratch/log" || {
  cat "$scratch/log" >&2
  exit 1
}
