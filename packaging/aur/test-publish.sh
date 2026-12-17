#!/usr/bin/env bash
# SPDX-License-Identifier: 0BSD
# Exercise the actual publisher, including its second-run behavior, on local remotes.
set -euo pipefail
root="$(cd -- "$(dirname -- "$0")/../.." && pwd)"
scratch="$(mktemp -d)"
trap 'rm -rf -- "$scratch"' EXIT

# Allow local Git only. A failed URL rewrite must never contact the real AUR.
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
export GIT_ALLOW_PROTOCOL=file
export GIT_CONFIG_COUNT=2
export GIT_CONFIG_KEY_0="url.file://$scratch/.insteadOf"
export GIT_CONFIG_VALUE_0=ssh://aur@aur.archlinux.org/
export GIT_CONFIG_KEY_1="$GIT_CONFIG_KEY_0"
export GIT_CONFIG_VALUE_1=https://aur.archlinux.org/
export GIT_AUTHOR_NAME="Local test" GIT_COMMITTER_NAME="Local test"
export GIT_AUTHOR_EMAIL=test@example.invalid GIT_COMMITTER_EMAIL=test@example.invalid
export AUR_SSH_PRIVATE_KEY=unused
unset GITHUB_OUTPUT
export GITHUB_STEP_SUMMARY="$scratch/summary"

# Supply stable prepared recipes in a disposable workspace. The real publisher
# still stages, compares, commits and pushes them through its normal entrypoints.
mkdir -p "$scratch/workspace/packaging/aur"
cd "$scratch/workspace"
cp "$root/packaging/aur/"{publish.sh,known_hosts,arch-image} packaging/aur/
cat > packaging/aur/prepare.py <<'PYTHON'
import argparse
import shutil
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("variant")
parser.add_argument("--output", type=Path)
args = parser.parse_args()
for variant in ("bin", "git") if args.variant == "both" else (args.variant,):
    name = f"gentle-shell-gpui-{variant}"
    shutil.copytree(Path("out") / name, args.output / name)
PYTHON
for variant in bin git; do
  git init --bare --initial-branch=master "$scratch/gentle-shell-gpui-$variant.git"
done
if [[ ${GITHUB_ACTIONS:-} == true ]]; then
  # Exercise the real --recheck path once, then replay the exact recipes offline.
  cp -R "$root/out" .
  "$root/packaging/aur/publish.sh" both --publish
  unset GITHUB_ACTIONS
else
  for variant in bin git; do
    name="gentle-shell-gpui-$variant"
    recipe="out/$name"
    mkdir -p "$recipe"
    printf 'pkgbase = %s\n\tpkgver = 1.0.0\n\tpkgrel = 1\n' "$name" > "$recipe/.SRCINFO"
    printf '\tsha256sums = %064d\n' 0 >> "$recipe/.SRCINFO"
    printf 'pkgname=%s\npkgver=1.0.0\npkgrel=1\n' "$name" > "$recipe/PKGBUILD"
    cp "$root/LICENSE" "$root/packaging/aur/"{LICENSE.gpui,REUSE.toml} "$recipe/"
  done
  packaging/aur/publish.sh both --publish
fi
packaging/aur/publish.sh both --publish

for variant in bin git; do
  name="gentle-shell-gpui-$variant"
  repo="$scratch/$name.git"
  [[ "$(git -C "$repo" rev-list --count master)" == 1 ]]
  mkdir "$scratch/$name"
  git -C "$repo" archive master | tar -x -C "$scratch/$name"
  diff -ru "out/$name" "$scratch/$name"
done

env -u AUR_SSH_PRIVATE_KEY packaging/aur/publish.sh both --check

# Check through the public URL with the validated CI recipes and no SSH key.
check() {
  env -u AUR_SSH_PRIVATE_KEY GITHUB_ACTIONS=true \
    packaging/aur/publish.sh "${1:-both}" --check > "$scratch/check.log" 2>&1
}
check
for variant in bin git; do
  grep -F "gentle-shell-gpui-$variant — unchanged" "$scratch/check.log"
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

if check; then
  echo "Expected check to report the git conflict" >&2
  exit 1
fi
grep -F 'gentle-shell-gpui-bin — pending upgrade' "$scratch/check.log"
grep -F 'gentle-shell-gpui-git — conflict' "$scratch/check.log"
grep -F 'diff --git a/PKGBUILD b/PKGBUILD' "$scratch/check.log"
check bin
grep -F 'gentle-shell-gpui-bin — pending upgrade' "$scratch/summary"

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

# Restore version eligibility for git, then reject its push after bin succeeds.
sed -i '/epoch = /d' "$work/.SRCINFO"
git -C "$work" commit --quiet -am 'Restore upgrade eligibility'
git -C "$work" push --quiet origin master
git_remote="$scratch/gentle-shell-gpui-git.git"
bin_remote="$scratch/gentle-shell-gpui-bin.git"
bin_before="$(git -C "$bin_remote" rev-parse master)"
git_before="$(git -C "$git_remote" rev-parse master)"
hook="$git_remote/hooks/pre-receive"
printf '#!/bin/sh\nexit 1\n' > "$hook"
chmod +x "$hook"
if packaging/aur/publish.sh both --publish > "$scratch/log" 2>&1; then
  echo "Expected the second push to fail" >&2
  exit 1
fi
grep -F 'gentle-shell-gpui-git — push failed' "$scratch/summary"
bin_published="$(git -C "$bin_remote" rev-parse master)"
[[ $bin_published != "$bin_before" ]]
[[ "$(git -C "$git_remote" rev-parse master)" == "$git_before" ]]
check
grep -F 'gentle-shell-gpui-bin — unchanged' "$scratch/check.log"
grep -F 'gentle-shell-gpui-git — pending upgrade' "$scratch/check.log"
rm -- "$hook"
packaging/aur/publish.sh both --publish
[[ "$(git -C "$bin_remote" rev-parse master)" == "$bin_published" ]]
[[ "$(git -C "$git_remote" rev-parse master^)" == "$git_before" ]]
check

# Missing published metadata and unavailable remotes must fail closed.
git -C "$work" pull --ff-only --quiet
git -C "$work" rm --quiet .SRCINFO
git -C "$work" commit --quiet -m 'Remove published metadata'
git -C "$work" push --quiet origin master
if check git; then
  echo "Expected missing published metadata to fail" >&2
  exit 1
fi
grep -F 'gentle-shell-gpui-git — check failed during preflight' "$scratch/check.log"
mv -- "$git_remote" "$git_remote.unavailable"
if check git; then
  echo "Expected an unavailable remote to fail" >&2
  exit 1
fi
grep -F 'gentle-shell-gpui-git — check failed during preflight' "$scratch/check.log"
