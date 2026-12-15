#!/usr/bin/env python3
# SPDX-License-Identifier: 0BSD
"""Verify upstream downloads and render the two AUR package repositories."""

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
APP = "gentle-shell-gpui"
REPO = f"Gentleman-Programming/{APP}"
GITHUB = f"https://github.com/{REPO}"
ARCH_IMAGE = "docker.io/library/archlinux@sha256:77c25013573c376b92eb96021aa0e2920d7430c0cb81c44dcfe98838d4b05b4a"


def download(url, limit):
    return subprocess.check_output([
        "curl", "--fail", "--silent", "--show-error", "--location",
        "--proto", "=https", "--max-filesize", str(limit), "--retry", "2",
        "--max-time", "90", url,
    ])


def latest_binary():
    endpoint = f"repos/{REPO}/releases/latest"
    if os.getenv("GH_TOKEN"):
        response = subprocess.check_output(["gh", "api", endpoint], timeout=60)
    else:
        response = download(f"https://api.github.com/{endpoint}", 2**20)
    release = json.loads(response)
    tag = release["tag_name"]
    if release["draft"] or release["prerelease"] or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        raise ValueError("Expected a stable vMAJOR.MINOR.PATCH release")
    version = tag[1:]
    filename = f"{APP}-{version}-linux-x86_64.tar.gz"
    base = f"{GITHUB}/releases/download/{tag}/"
    assets = {a["name"]: a["digest"] for a in release["assets"] if a["state"] == "uploaded"}
    digests = []
    for name in (filename, "SHA256SUMS"):
        match = re.fullmatch(r"sha256:([0-9a-f]{64})", assets.get(name) or "")
        if not match:
            raise ValueError(f"Missing or invalid GitHub digest for {name}")
        digests.append(match[1])
    return version, digests[0], base + filename, digests[1]


def verify_release_checksums(url, digest, sums_digest):
    base, filename = url.rsplit("/", 1)
    sums = download(f"{base}/SHA256SUMS", 65536)
    if hashlib.sha256(sums).hexdigest() != sums_digest:
        raise ValueError("GitHub digest mismatch for SHA256SUMS")
    hashes = re.findall(rf"^([0-9a-f]{{64}})  {re.escape(filename)}$", sums.decode(), re.M)
    if hashes != [digest]:
        raise ValueError("Missing or conflicting release checksum")


def published_binary_is_current(version, digest):
    # This lookup skips work only. The publisher checks the AUR Git state before pushing.
    try:
        current = download(f"https://aur.archlinux.org/cgit/aur.git/plain/.SRCINFO?h={APP}-bin", 65536)
    except subprocess.CalledProcessError:
        return False
    if not current.startswith(f"pkgbase = {APP}-bin\n".encode()):
        return False
    published = re.search(rb"^\tpkgver = ([0-9]+\.[0-9]+\.[0-9]+)$", current, re.M)
    if not published:
        return False
    published_version = published[1].decode("ascii")
    if tuple(map(int, published_version.split("."))) > tuple(map(int, version.split("."))):
        raise ValueError("Release is older than the version published on AUR")
    if published_version != version:
        return False
    published_hash = re.search(rb"^\tsha256sums = (.+)$", current, re.M)
    if not published_hash or published_hash[1] != digest.encode("ascii"):
        raise ValueError("The published digest has changed for the same release")
    return True


def check_archive(data, version, digest):
    # Inspect only. Never extract or run files from a release in the workflow.
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Invalid archive checksum")
    folder = f"{APP}-{version}"
    binaries = {APP, "gentle-shell-server"}
    expected = {f"{folder}/{name}" for name in binaries | {APP + ".desktop", APP + ".png"}}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r|gz") as tar:
        for entry in tar:
            if entry.name == folder and entry.isdir():
                continue
            if entry.name not in expected or not entry.isreg() or not 0 < entry.size <= 256 * 2**20:
                raise ValueError("Unexpected archive entry")
            expected.remove(entry.name)
            if Path(entry.name).name in binaries:
                header = tar.extractfile(entry).read(20)
                if not entry.mode & 0o111 or header[:6] != b"\x7fELF\x02\x01" or header[18:20] != b"\x3e\x00":
                    raise ValueError("Expected an executable x86_64 ELF binary")
    if expected:
        raise ValueError("Incomplete release archive")


def binary_recipe(version, digest):
    template = (HERE / "PKGBUILD.bin").read_text()
    baseline = re.search(r"^pkgver=(.+)$", template, re.M)[1]
    old_hash = re.search(r"^sha256sums=\('([0-9a-f]{64})'", template, re.M)[1]
    if tuple(map(int, version.split("."))) < tuple(map(int, baseline.split("."))):
        raise ValueError("Release is older than the local recipe")
    if version == baseline and digest != old_hash:
        raise ValueError("Upstream has replaced the pinned binary")
    if version != baseline:
        template = re.sub(r"^pkgrel=.+$", "pkgrel=1", template, flags=re.M)
    return template.replace(f"pkgver={baseline}", f"pkgver={version}").replace(old_hash, digest)


def srcinfo(directory):
    if shutil.which("makepkg"):
        return subprocess.check_output(["makepkg", "--printsrcinfo"], cwd=directory)
    # Ubuntu runners only need makepkg for metadata. The container sees one read-only recipe.
    return subprocess.check_output([
        "docker", "run", "--rm", "--network=none", "--cap-drop=ALL",
        "--security-opt=no-new-privileges", "--user=65534:65534",
        "--mount", f"type=bind,src={directory}/PKGBUILD,dst=/recipe,readonly",
        "--workdir=/tmp", "--env=HOME=/tmp", ARCH_IMAGE,
        "bash", "-ec", "cp /recipe PKGBUILD && makepkg --printsrcinfo",
    ])


def render(variant, recipe, output):
    directory = output / f"{APP}-{variant}"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "PKGBUILD").write_text(recipe)
    for source in [ROOT / "LICENSE", HERE / "REUSE.toml", HERE / "LICENSE.gpui"]:
        shutil.copyfile(source, directory / source.name)
    info = srcinfo(directory)
    if not info.startswith(f"pkgbase = {APP}-{variant}\n".encode()):
        raise ValueError("Unexpected makepkg output")
    if hashlib.sha256((directory / "LICENSE.gpui").read_bytes()).hexdigest().encode() not in info:
        raise ValueError("License checksum mismatch")
    (directory / ".SRCINFO").write_bytes(info)
    print(f"Generated {directory}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", choices=["bin", "git", "both"], default="both", nargs="?")
    parser.add_argument("--output", type=Path, default=ROOT / "out")
    parser.add_argument("--scheduled", action="store_true", help="Skip unchanged binary releases")
    parser.add_argument("--recheck", action="store_true", help="Match the previous validation job")
    args = parser.parse_args()
    output = args.output.resolve()
    if args.package in ("bin", "both"):
        version, digest, url, sums_digest = latest_binary()
        recipe = binary_recipe(version, digest)
        if args.scheduled and published_binary_is_current(version, digest):
            print("AUR already has this release")
            return
        if args.recheck and (version, digest) != (os.environ["VERIFIED_VERSION"], os.environ["VERIFIED_SHA256"]):
            raise ValueError("Release changed between validation and publication")
        verify_release_checksums(url, digest, sums_digest)
        if not args.recheck:
            check_archive(download(url, 128 * 2**20), version, digest)
        render("bin", recipe, output)
        if "GITHUB_OUTPUT" in os.environ:
            with open(os.environ["GITHUB_OUTPUT"], "a") as result:
                print(f"version={version}\nsha256={digest}", file=result)
    if args.package in ("git", "both"):
        subprocess.run(["git", "ls-remote", "--exit-code", f"{GITHUB}.git", "refs/heads/main"],
                       check=True, stdout=subprocess.DEVNULL, timeout=60)
        render("git", (HERE / "PKGBUILD.git").read_text(), output)
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a") as result:
            print("ready=true", file=result)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, tarfile.TarError, subprocess.SubprocessError) as error:
        sys.exit(f"Package preparation failed: {error}")
