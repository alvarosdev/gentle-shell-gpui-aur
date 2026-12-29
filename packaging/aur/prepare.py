#!/usr/bin/env python3
# SPDX-License-Identifier: 0BSD
"""Verify upstream downloads and render the two AUR package repositories."""

import argparse
import base64
import gzip
import hashlib
import io
import itertools
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import zlib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
APP = "gentle-shell-gpui"
REPO = f"Gentleman-Programming/{APP}"
GITHUB = f"https://github.com/{REPO}"
ARCH_IMAGE = (HERE / "arch-image").read_text().strip()
MAX_ENTRIES = 1000
MAX_FILE = 256 * 2**20
# Accept only a plain list of capitalized names, so prose cannot pass as a copyright holder.
NAME = r"(?:[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ'-]*|and|the|its|of|contributors|authors|team|de|van|von)"
COPYRIGHT = re.compile(rf"Copyright (?:(?:\([cC]\)|©) )?[0-9]{{4}}(?:(?:-|–|, ?)[0-9]{{4}}){{0,3}},?"
                       rf"(?: {NAME},?){{1,15}}\.?")
# Title-case terms look like names. False positives only cause a manual review.
TERMS = re.compile(r"licen[cs]|commercial|permi|prohibit|forbid|restrict|requir|reserv|warrant|patent|gpl"
                   r"|\b(?:not?|non|never|for|uses?|used|using|only|must|may|shall|cannot|except|excluding"
                   r"|without|rights?|sale|resale|sell|fees?|paid|pay|terms?|under|subject|if|you|is|are)\b", re.I)


def download(url, limit):
    return subprocess.check_output([
        "curl", "--fail", "--silent", "--show-error", "--location",
        "--proto", "=https", "--max-filesize", str(limit), "--retry", "2",
        "--max-time", "90", url,
    ])


def github_api(path):
    endpoint = f"repos/{REPO}/{path}"
    if os.getenv("GH_TOKEN"):
        response = subprocess.check_output(["gh", "api", endpoint], timeout=60)
    else:
        response = download(f"https://api.github.com/{endpoint}", 2**20)
    return json.loads(response)


def git_blob(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


def license_terms(text):
    """Return the title and terms, without the copyright lines between them or the layout."""
    lines = [line for raw in text.splitlines() if (line := " ".join(raw.split()))]
    terms = list(itertools.dropwhile(
        lambda line: len(line) <= 120 and COPYRIGHT.fullmatch(line) and not TERMS.search(line), lines[1:]))
    if not 1 <= len(lines) - 1 - len(terms) <= 5:
        raise ValueError("Expected one to five copyright lines")
    return lines[0], " ".join(terms)


def reviewed_license(sha):
    """Return the upstream LICENSE, or None if its terms differ from the reviewed copy."""
    bundled = (HERE / "LICENSE.gpui").read_bytes()
    if sha == git_blob(bundled):
        return bundled
    try:
        data = base64.b64decode(github_api(f"git/blobs/{sha}")["content"])
        if (git_blob(data) == sha and len(data) <= 16384
                and license_terms(data.decode()) == license_terms(bundled.decode())):
            return data
    except ValueError:
        pass  # Undecodable content needs the same review as different terms.
    return None


def check_upstream(ref, *, development=False):
    # Read the manifest blob from the selected tree.
    tree = github_api(f"git/trees/{ref}?recursive=1")
    if tree["truncated"]:
        raise ValueError("Cannot verify an incomplete upstream tree")
    files = {item["path"]: item["sha"] for item in tree["tree"] if item["type"] == "blob"}
    # LICENSE.gpui is the reviewed copy of the upstream LICENSE. Other terms or files need a new review.
    unreviewed = sorted(path for path in files if path != "LICENSE"
                        and re.fullmatch(r"(LICENSE|LICENCE|COPYING)(\.[^/]+)?", path, re.I))
    license_text = None
    if not unreviewed and "LICENSE" in files:
        license_text = reviewed_license(files["LICENSE"])
        if license_text is None:
            unreviewed = ["LICENSE"]
    if unreviewed:
        raise ValueError("Review the upstream license files and update LICENSE.gpui before publishing: "
                         + ", ".join(unreviewed))
    manifest = github_api(f"git/blobs/{files['Cargo.toml']}")
    cargo = tomllib.loads(base64.b64decode(manifest["content"]).decode())
    if cargo["workspace"]["package"]["license"] != "MIT":
        raise ValueError("Upstream license changed")
    if development:
        required = {"Cargo.lock", "packaging/linux/gentle-shell-gpui.desktop",
                    "packaging/icons/icon-512.png"}
        if missing := required - files.keys():
            raise ValueError(f"Missing development package sources: {sorted(missing)}")
        return files["Cargo.lock"]
    return license_text


def latest_binary():
    release = github_api("releases/latest")
    tag = release["tag_name"]
    if release["draft"] or release["prerelease"] or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        raise ValueError("Expected a stable vMAJOR.MINOR.PATCH release")
    version = tag[1:]
    filename = f"{APP}-{version}-linux-x86_64.tar.gz"
    base = f"{GITHUB}/releases/download/{tag}/"
    assets = {a.get("name"): a.get("digest") for a in (release.get("assets") or [])
              if a.get("state") == "uploaded"}
    digests = []
    for name in (filename, "SHA256SUMS"):
        asset_digest = assets.get(name)
        match = re.fullmatch(r"sha256:([0-9a-f]{64})", asset_digest) if isinstance(asset_digest, str) else None
        if not match:
            raise ValueError(f"Missing or invalid GitHub digest for {name}")
        digests.append(match[1])
    return version, digests[0], base + filename, digests[1]


def verify_release_checksums(url, digest, sums_digest):
    base, filename = url.rsplit("/", 1)
    sums = download(f"{base}/SHA256SUMS", 65536)
    if hashlib.sha256(sums).hexdigest() != sums_digest:
        raise ValueError("GitHub digest mismatch for SHA256SUMS")
    hashes = re.findall(rf"^([0-9a-f]{{64}}) [ *]{re.escape(filename)}$", sums.decode(), re.M)
    if hashes != [digest]:
        raise ValueError("Missing or conflicting release checksum")


def write_summary(args, message):
    if not args.recheck and (path := os.getenv("GITHUB_STEP_SUMMARY")):
        with open(path, "a", encoding="utf-8") as summary:
            print(message, file=summary)


def published_binary_is_current(args, version, digest):
    # This lookup skips work only. The publisher checks the AUR Git state before pushing.
    try:
        current = download(f"https://aur.archlinux.org/cgit/aur.git/plain/.SRCINFO?h={APP}-bin", 65536)
    except subprocess.CalledProcessError:
        current = b""
    published = re.search(rb"^\tpkgver = ([0-9]+\.[0-9]+\.[0-9]+)$", current, re.M)
    if not current.startswith(f"pkgbase = {APP}-bin\n".encode()) or not published:
        write_summary(args, "- Published AUR binary version unavailable")
        return False
    published_version = published[1].decode("ascii")
    write_summary(args, f"- Published AUR binary version: `{published_version}`")
    if tuple(map(int, published_version.split("."))) > tuple(map(int, version.split("."))):
        raise ValueError("Release is older than the version published on AUR")
    if published_version != version:
        return False
    published_hash = re.search(rb"^\tsha256sums = (.+)$", current, re.M)
    if not published_hash or published_hash[1] != digest.encode("ascii"):
        raise ValueError("The published digest has changed for the same release")
    return True


def check_elf(file, size):
    # ELF64 little-endian. Require the entry point to be in a file-backed executable segment.
    header = file.read(64)
    if len(header) != 64 or header[:7] != b"\x7fELF\x02\x01\x01":
        raise ValueError("Invalid ELF header")
    kind, machine, version, entry, offset = struct.unpack_from("<HHIQQ", header, 16)
    ehsize, stride, count = struct.unpack_from("<HHH", header, 52)
    if (kind not in (2, 3) or machine != 62 or version != 1 or not entry
            or ehsize != 64 or stride != 56 or offset < 64 or offset + count * stride > size):
        raise ValueError("Expected an executable x86_64 ELF binary")
    file.seek(offset)
    executable = False
    for _ in range(count):
        segment, flags, start, address, _, length, memory, _ = struct.unpack("<II6Q", file.read(stride))
        if start + length > size or (segment == 1 and length > memory):
            raise ValueError("Invalid ELF segment size")
        if segment == 1 and flags & 1 and address <= entry < address + length:
            executable = True
    if not executable:
        raise ValueError("Missing executable ELF segment")


def check_archive(data, version, digest):
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Invalid archive checksum")
    # tarfile stops at the tar end marker, before gzip necessarily checks its CRC and length.
    # Bound the expanded data and never create files named by the archive.
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as compressed, tempfile.TemporaryFile() as raw:
        while chunk := compressed.read(2**20):
            if raw.tell() + len(chunk) > 540 * 2**20:
                raise ValueError("Release archive too large")
            raw.write(chunk)
        raw.seek(0)
        with tarfile.open(fileobj=raw, mode="r:") as tar:
            check_members(tar, version)
            raw.seek(tar.offset)
            if raw.read(1024) != bytes(1024):
                raise ValueError("Invalid tar end marker")
            while padding := raw.read(65536):
                if any(padding):
                    raise ValueError("Unexpected data after tar end marker")


def check_icon(file, size):
    # Check PNG framing locally. CI also decodes the packaged image with Pillow.
    header = file.read(33)
    if (size < 57 or not header.startswith(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR")
            or header[16:24] != struct.pack(">II", 512, 512)
            or header[29:33] != struct.pack(">I", zlib.crc32(header[12:29]))):
        raise ValueError("Expected a 512x512 PNG icon")
    file.seek(size - 12)
    if file.read() != b"\0\0\0\0IEND\xaeB\x60\x82":
        raise ValueError("Invalid PNG end marker")


def check_extra(entry, folder, expected):
    # The recipe installs known names only, but makepkg extracts everything.
    parts = entry.name.split("/")
    if (parts[0] != folder or len(parts) < 2 or {"", ".", ".."} & set(parts) or "\0" in entry.name
            or any(entry.name.startswith(f"{name}/") for name in expected)
            or not (entry.isreg() or entry.isdir()) or entry.issparse() or entry.mode & 0o6000
            or entry.size > (0 if entry.isdir() else MAX_FILE)):
        raise ValueError("Unexpected archive entry")


def check_members(tar, version):
    folder = f"{APP}-{version}"
    binaries = {APP, "gentle-shell-server"}
    expected = {f"{folder}/{name}" for name in binaries | {APP + ".desktop", APP + ".png"}}
    seen = set()
    extra = []
    for count, entry in enumerate(tar, 1):
        if count > MAX_ENTRIES:
            raise ValueError("Unexpected number of archive entries")
        if entry.name == folder and entry.isdir():
            continue
        if entry.name in seen:
            raise ValueError("Unexpected duplicate archive entry")
        seen.add(entry.name)
        if entry.name not in expected:
            check_extra(entry, folder, expected)
            extra.append(entry.name)
            continue
        if not entry.isreg() or not 0 < entry.size <= MAX_FILE:
            raise ValueError("Unexpected archive entry")
        with tar.extractfile(entry) as file:
            if Path(entry.name).name in binaries:
                if not entry.mode & 0o111:
                    raise ValueError("Missing executable bit")
                check_elf(file, entry.size)
            elif entry.name.endswith(".png"):
                check_icon(file, entry.size)
            else:
                lines = file.read(65536).decode().splitlines()
                if (entry.size > 65536 or not {"[Desktop Entry]", "Type=Application", f"Icon={APP}"}.issubset(lines)
                        or not any(re.fullmatch(rf"Exec={APP}( .*)?", line) for line in lines)):
                    raise ValueError("Invalid desktop entry")
    if expected - seen:
        raise ValueError("Incomplete release archive")
    if extra:
        # Escape control characters and "##[", which GitHub reads as a command anywhere in a line.
        print("Ignored extra release entries: "
              + ", ".join(ascii(name[:200]).replace("#", r"\x23") for name in extra))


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


def render(variant, recipe, output, license_text=None):
    directory = output / f"{APP}-{variant}"
    directory.mkdir(parents=True, exist_ok=True)
    for source in [ROOT / "LICENSE", HERE / "REUSE.toml", HERE / "LICENSE.gpui"]:
        shutil.copyfile(source, directory / source.name)
    if license_text is not None:
        bundled = (HERE / "LICENSE.gpui").read_bytes()
        recipe = recipe.replace(hashlib.sha256(bundled).hexdigest(), hashlib.sha256(license_text).hexdigest())
        (directory / "LICENSE.gpui").write_bytes(license_text)
    (directory / "PKGBUILD").write_text(recipe)
    info = srcinfo(directory)
    if not info.startswith(f"pkgbase = {APP}-{variant}\n".encode()):
        raise ValueError("Unexpected makepkg output")
    if hashlib.sha256((directory / "LICENSE.gpui").read_bytes()).hexdigest().encode() not in info:
        raise ValueError("License checksum mismatch")
    (directory / ".SRCINFO").write_bytes(info)
    print(f"Generated {directory}")


def prepare_git(args, output):
    if args.recheck:
        commit = os.environ.get("VERIFIED_GIT_COMMIT", "")
    else:
        commit = github_api("git/ref/heads/main")["object"]["sha"]
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Expected a full upstream Git commit")
    lock_sha = check_upstream(commit, development=True)
    render("git", (HERE / "PKGBUILD.git").read_text(), output)
    write_summary(args, f"### Development package\n\n- Verified upstream commit: `{commit}`\n")
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a") as result:
            print(f"git_commit={commit}", file=result)
            print(f"lock_sha={lock_sha}", file=result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", choices=["bin", "git", "both"], default="both", nargs="?")
    parser.add_argument("--output", type=Path, default=ROOT / "out")
    parser.add_argument("--scheduled", action="store_true", help="Skip unchanged binary releases")
    parser.add_argument("--recheck", action="store_true", help="Match the previous validation job")
    args = parser.parse_args()
    output = args.output.resolve()
    ready = False
    if args.package in ("bin", "both"):
        ready = prepare_binary(args, output)
    if args.package in ("git", "both"):
        prepare_git(args, output)
        ready = True
    if ready and "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a") as result:
            print("ready=true", file=result)


def prepare_binary(args, output):
    version, digest, url, sums_digest = latest_binary()
    recipe = binary_recipe(version, digest)
    write_summary(args, f"### Binary package\n\n- Upstream release: `{version}`")
    if args.scheduled and published_binary_is_current(args, version, digest):
        print("AUR already has this release")
        write_summary(args, "- Skipped: AUR already has this release and matching SHA-256.\n")
        return False
    if args.recheck and (version, digest) != (os.environ["VERIFIED_VERSION"], os.environ["VERIFIED_SHA256"]):
        raise ValueError("Release changed between validation and publication")
    license_text = check_upstream(f"v{version}")
    verify_release_checksums(url, digest, sums_digest)
    if not args.recheck:
        check_archive(download(url, 128 * 2**20), version, digest)
        write_summary(args, f"- Verified SHA-256: `{digest}`\n")
    render("bin", recipe, output, license_text)
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a") as result:
            print(f"version={version}\nsha256={digest}", file=result)
    return True


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, EOFError, zlib.error, tarfile.TarError, subprocess.SubprocessError) as error:
        sys.exit(f"Package preparation failed: {error}")
