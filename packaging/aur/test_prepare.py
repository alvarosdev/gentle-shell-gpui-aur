# SPDX-License-Identifier: 0BSD
"""Exercise release selection, retries and upstream metadata without a network."""

import base64
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import prepare


class ScheduledBinaryTest(unittest.TestCase):
    def setUp(self):
        self.version = "10.2.0"
        self.filename = f"{prepare.APP}-{self.version}-linux-x86_64.tar.gz"
        self.base = f"{prepare.GITHUB}/releases/download/v{self.version}"
        self.archive = b"test archive"
        self.digest = hashlib.sha256(self.archive).hexdigest()
        self.manifest = f"{self.digest}  {self.filename}\n".encode()
        self.aur = f"https://aur.archlinux.org/cgit/aur.git/plain/.SRCINFO?h={prepare.APP}-bin"
        self.api = f"https://api.github.com/repos/{prepare.REPO}/releases/latest"
        self.args = ["prepare.py", "bin", "--scheduled"]
        self.requests = []
        self.release = json.dumps({
            "tag_name": f"v{self.version}",
            "draft": False,
            "prerelease": False,
            "assets": [
                {"name": self.filename, "state": "uploaded", "digest": f"sha256:{self.digest}"},
                {"name": "SHA256SUMS", "state": "uploaded",
                 "digest": "sha256:" + hashlib.sha256(self.manifest).hexdigest()},
            ],
        }).encode()

    def run_scheduled(self, published, published_digest, verified=None):
        srcinfo = (f"pkgbase = {prepare.APP}-bin\n\tpkgver = {published}\n"
                   f"\tsha256sums = {published_digest}\n\tsha256sums = {self.digest}\n")
        responses = {self.api: self.release, self.aur: srcinfo.encode(),
                     f"https://api.github.com/repos/{prepare.REPO}/git/ref/heads/main":
                         json.dumps({"object": {"sha": "a" * 40}}).encode(),
                     f"{self.base}/SHA256SUMS": self.manifest,
                     f"{self.base}/{self.filename}": self.archive}

        def download(url, _limit):
            self.requests.append(url)
            return responses[url]

        with (tempfile.TemporaryDirectory() as directory,
              patch.object(sys, "argv", self.args), patch.dict(prepare.os.environ, verified or {}, clear=True),
              patch.object(prepare, "download", side_effect=download),
              patch.object(prepare, "check_upstream"),
              patch.object(prepare, "check_archive") as check_archive,
              patch.object(prepare, "render") as render):
            summary = Path(directory) / "summary"
            outputs = Path(directory) / "outputs"
            prepare.os.environ.update(GITHUB_STEP_SUMMARY=str(summary), GITHUB_OUTPUT=str(outputs))
            prepare.main()
            self.summary = summary.read_text() if summary.exists() else ""
            self.outputs = outputs.read_text() if outputs.exists() else ""
        return check_archive, render

    def test_current_release_skips_downloads_and_render(self):
        archive, render = self.run_scheduled(self.version, self.digest)
        self.assertEqual(self.requests, [self.api, self.aur])
        archive.assert_not_called()
        render.assert_not_called()
        self.assertIn(f"Upstream release: `{self.version}`", self.summary)
        self.assertIn(f"Published AUR binary version: `{self.version}`", self.summary)
        self.assertIn("Skipped: AUR already has this release", self.summary)
        self.assertNotIn("Verified SHA-256", self.summary)
        self.assertEqual(self.outputs, "")

    def test_new_release_checks_manifest_then_archive(self):
        archive, render = self.run_scheduled("9.9.0", "a" * 64)
        self.assertEqual(self.requests, [self.api, self.aur,
                                         f"{self.base}/SHA256SUMS", f"{self.base}/{self.filename}"])
        archive.assert_called_once_with(self.archive, self.version, self.digest)
        render.assert_called_once()
        self.assertIn("Published AUR binary version: `9.9.0`", self.summary)
        self.assertIn(f"Verified SHA-256: `{self.digest}`", self.summary)
        self.assertEqual(self.outputs, f"version={self.version}\nsha256={self.digest}\nready=true\n")

    def test_replacement_is_rejected_before_download(self):
        with self.assertRaisesRegex(ValueError, "published digest has changed"):
            self.run_scheduled(self.version, "a" * 64)
        self.assertEqual(self.requests, [self.api, self.aur])

    def test_downgrade_is_rejected_before_download(self):
        with self.assertRaisesRegex(ValueError, "older than the version published"):
            self.run_scheduled("10.10.0", self.digest)
        self.assertEqual(self.requests, [self.api, self.aur])

    def test_both_still_renders_git_when_bin_is_current(self):
        self.args[1] = "both"
        archive, render = self.run_scheduled(self.version, self.digest)
        archive.assert_not_called()
        render.assert_called_once()
        self.assertEqual(render.call_args.args[0], "git")

    def test_recheck_requires_the_validated_release(self):
        with (patch.dict(prepare.os.environ, {"VERIFIED_VERSION": self.version, "VERIFIED_SHA256": "0" * 64}),
              patch.object(sys, "argv", ["prepare.py", "bin", "--recheck"]),
              patch.object(prepare, "github_api", return_value=json.loads(self.release)),
              patch.object(prepare, "download") as download):
            with self.assertRaisesRegex(ValueError, "changed between"):
                prepare.main()
            download.assert_not_called()

    def test_aur_unavailable_does_not_skip_validation(self):
        archive, render = self.run_scheduled("[untrusted](https://example.org)", self.digest)
        archive.assert_called_once()
        render.assert_called_once()
        self.assertIn("Published AUR binary version unavailable", self.summary)
        self.assertNotIn("example.org", self.summary)

    def test_aur_download_failure_does_not_skip_validation(self):
        release = json.loads(self.release)
        with (patch.object(sys, "argv", self.args),
              patch.dict(prepare.os.environ, clear=True),
              patch.object(prepare, "github_api", return_value=release),
              patch.object(prepare, "check_upstream"),
              patch.object(prepare, "download", side_effect=[
                  subprocess.CalledProcessError(22, "curl"), self.manifest, self.archive]),
              patch.object(prepare, "check_archive") as archive,
              patch.object(prepare, "render")):
            prepare.main()
        archive.assert_called_once_with(self.archive, self.version, self.digest)

    def test_missing_or_incomplete_release_assets(self):
        assets = json.loads(self.release)["assets"]
        for metadata, missing in [
            (None, self.filename),
            (assets[:1], "SHA256SUMS"),
            ([{**assets[0], "state": "new"}, assets[1]], self.filename),
            ([{"name": self.filename, "state": "uploaded"}, assets[1]], self.filename),
        ]:
            with self.subTest(metadata=metadata):
                release = json.loads(self.release)
                if metadata is None:
                    del release["assets"]
                else:
                    release["assets"] = metadata
                with (patch.object(prepare, "github_api", return_value=release),
                      self.assertRaises(ValueError) as error):
                    prepare.latest_binary()
                self.assertEqual(str(error.exception), f"Missing or invalid GitHub digest for {missing}")

    def test_binary_recheck_does_not_write_summary(self):
        self.args = ["prepare.py", "bin", "--recheck"]
        archive, render = self.run_scheduled(self.version, self.digest, {
            "VERIFIED_VERSION": self.version, "VERIFIED_SHA256": self.digest,
        })
        archive.assert_not_called()
        render.assert_called_once()
        self.assertEqual(self.summary, "")

    def test_reject_conflicting_manifest_entries(self):
        manifest = self.manifest + f"{'0' * 64} *{self.filename}\n".encode()
        with patch.object(prepare, "download", return_value=manifest):
            with self.assertRaisesRegex(ValueError, "conflicting"):
                prepare.verify_release_checksums(f"{self.base}/{self.filename}", self.digest,
                                                 hashlib.sha256(manifest).hexdigest())

    def test_manifest_digest_is_checked(self):
        with patch.object(prepare, "download", return_value=self.manifest):
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                prepare.verify_release_checksums(f"{self.base}/{self.filename}", self.digest, "0" * 64)

    def test_new_version_resets_pkgrel(self):
        recipe = prepare.binary_recipe(self.version, self.digest)
        self.assertIn("\npkgrel=1\n", recipe)
        self.assertIn(f"pkgver={self.version}\n", recipe)


class UpstreamTest(unittest.TestCase):
    development_files = {"Cargo.lock": "456", "packaging/linux/gentle-shell-gpui.desktop": "123",
                         "packaging/icons/icon-512.png": "123"}
    bundled = (prepare.HERE / "LICENSE.gpui").read_text()
    copyright = bundled.splitlines()[2]

    def check_tree(self, license_name, extra=None, upstream=None, development=True):
        files = {"Cargo.toml": "123", **(extra or {})}
        blobs = []
        if upstream is not None:
            files["LICENSE"] = prepare.git_blob(upstream)
            blobs = [{"content": base64.encodebytes(upstream).decode()}]
        tree = {"truncated": False, "tree": [
            {"path": name, "type": "blob", "sha": sha} for name, sha in files.items()
        ]}
        manifest = f'[workspace.package]\nlicense = "{license_name}"'.encode()
        with patch.object(prepare, "github_api", side_effect=[
                tree, *blobs, {"content": base64.b64encode(manifest)}]):
            return prepare.check_upstream("a" * 40, development=development)

    def reviewed_license(self):
        return subprocess.check_output(
            ["git", "hash-object", "--no-filters", prepare.HERE / "LICENSE.gpui"], text=True).strip()

    def test_license_change_requires_review(self):
        with self.assertRaisesRegex(ValueError, "license changed"):
            self.check_tree("Apache-2.0")

    def test_reviewed_license_is_accepted(self):
        files = {"LICENSE": self.reviewed_license(), **self.development_files}
        self.assertEqual(self.check_tree("MIT", files), "456")

    def test_missing_license_file_is_accepted(self):
        self.assertEqual(self.check_tree("MIT", self.development_files), "456")

    def test_modified_license_requires_review(self):
        with self.assertRaisesRegex(ValueError, "Review the upstream license files.*: LICENSE$"):
            self.check_tree("MIT", {"LICENSE": "123", **self.development_files})

    def test_copyright_and_layout_changes_are_accepted(self):
        for name, line in {
            "year": self.copyright.replace("2026", "2026-2027"),
            "holder": "Copyright (c) 2027 Alan Buscaglia, Gentleman Programming and contributors",
            "several": f"{self.copyright}\nCopyright © 2027 José O'Brien, Example Inc.",
            "layout": self.copyright + "  \r\n",
        }.items():
            with self.subTest(name):
                upstream = self.bundled.replace(self.copyright, line).encode()
                self.assertEqual(self.check_tree("MIT", upstream=upstream, development=False), upstream)

    def test_changed_license_terms_require_review(self):
        for name, text in {
            "extra clause": self.bundled + "\nCommercial use requires a paid agreement.\n",
            "removed term": self.bundled.replace(", sublicense,", ","),
            "altered term": self.bundled.replace("without restriction", "with restriction"),
            "other license": "Apache License\n\n" + self.copyright + "\n\nVersion 2.0, January 2004\n",
            "no copyright": self.bundled.replace(self.copyright, ""),
            "copyright before title": self.copyright + "\n" + self.bundled.replace(self.copyright, ""),
            "copyright after terms": self.bundled + "\nCopyright (c) 2027 Example\n",
            "too large": self.bundled + " " * 20000,
            "empty": "",
        }.items():
            with self.subTest(name), self.assertRaisesRegex(ValueError, "Review the upstream license.*: LICENSE$"):
                self.check_tree("MIT", upstream=text.encode())
        with self.assertRaisesRegex(ValueError, "Review the upstream license.*: LICENSE$"):
            self.check_tree("MIT", upstream=self.bundled.encode() + b"\xff")

    def test_clause_disguised_as_copyright_requires_review(self):
        for line in (
            "Copyright (c) 2026 Example. Commercial use requires a paid agreement",
            "Copyright (c) 2026 Example, not for resale",
            "Copyright (c) 2026 Example Non-Commercial Use Only",
            "Copyright (c) 2026 Example, Military Use Prohibited",
            "Copyright (c) 2026 Example All Rights Reserved",
            "Copyright (c) 2026 Example (see NOTES.md)",
            "Copyright (c) 2026 Example under GPLv3",
            "Copyright holders may revoke this at any time",
            "Copyright (c) 2026 " + "Examplecompany " * 10,
            "Copyright (c) 2026 Example\nand must be paid",
            "Copyright (c) 2026 Example\n" * 6,
        ):
            with self.subTest(line), self.assertRaisesRegex(ValueError, "Review the upstream license"):
                self.check_tree("MIT", upstream=self.bundled.replace(self.copyright, line).encode())

    def rendered(self, variant, upstream, recheck=False):
        """Render through the command line, with only the network and makepkg replaced."""
        version, digest = "10.2.0", "d" * 64
        files = {"Cargo.toml": "manifest", **self.development_files}
        blobs = {"manifest": b'[workspace.package]\nlicense = "MIT"'}
        if upstream is not None:
            files["LICENSE"] = prepare.git_blob(upstream)
            blobs[files["LICENSE"]] = upstream

        def api(path):
            if path.startswith("git/trees/"):
                return {"truncated": False, "tree": [
                    {"path": name, "type": "blob", "sha": sha} for name, sha in files.items()]}
            if path == "git/ref/heads/main":
                return {"object": {"sha": "a" * 40}}
            return {"content": base64.b64encode(blobs[path.removeprefix("git/blobs/")])}

        def srcinfo(directory):
            return f"pkgbase = {prepare.APP}-{variant}\n".encode() + (directory / "PKGBUILD").read_bytes()

        with (tempfile.TemporaryDirectory() as output,
              patch.dict(prepare.os.environ, {"VERIFIED_VERSION": version, "VERIFIED_SHA256": digest,
                                              "VERIFIED_GIT_COMMIT": "a" * 40}, clear=True),
              patch.object(sys, "argv", ["prepare.py", variant, "--output", output]
                           + ["--recheck"] * recheck),
              patch.object(prepare, "latest_binary", return_value=(version, digest, "url", "sums")),
              patch.object(prepare, "verify_release_checksums"), patch.object(prepare, "download"),
              patch.object(prepare, "check_archive"), patch.object(prepare, "github_api", side_effect=api),
              patch.object(prepare, "srcinfo", side_effect=srcinfo)):
            prepare.main()
            directory = Path(output) / f"{prepare.APP}-{variant}"
            return {path.name: path.read_bytes() for path in directory.iterdir()}

    def test_binary_ships_the_upstream_license(self):
        upstream = self.bundled.replace("2026", "2027").encode()
        files = self.rendered("bin", upstream)
        self.assertEqual(files["LICENSE.gpui"], upstream)
        for name in ("PKGBUILD", ".SRCINFO"):
            self.assertIn(hashlib.sha256(upstream).hexdigest().encode(), files[name])
            self.assertNotIn(hashlib.sha256(self.bundled.encode()).hexdigest().encode(), files[name])
        self.assertEqual(self.rendered("bin", upstream, recheck=True), files)
        self.assertEqual((prepare.HERE / "LICENSE.gpui").read_text(), self.bundled)

    def test_binary_without_upstream_license_ships_the_bundled_copy(self):
        files = self.rendered("bin", None)
        self.assertEqual(files["LICENSE.gpui"], self.bundled.encode())
        self.assertIn(hashlib.sha256(self.bundled.encode()).hexdigest().encode(), files["PKGBUILD"])

    def test_git_ships_the_bundled_license(self):
        files = self.rendered("git", self.bundled.replace("2026", "2027").encode())
        self.assertEqual(files["LICENSE.gpui"], self.bundled.encode())
        self.assertEqual(files["PKGBUILD"], (prepare.HERE / "PKGBUILD.git").read_bytes())

    def test_other_license_file_requires_review(self):
        reviewed = self.reviewed_license()
        for name in ("LICENSE.md", "COPYING", "LICENCE", "license"):
            with self.subTest(name), self.assertRaisesRegex(
                    ValueError, f"Review the upstream license files.*: {name}$"):
                self.check_tree("MIT", {"LICENSE": reviewed, name: reviewed, **self.development_files})

    def test_missing_development_files(self):
        with self.assertRaisesRegex(ValueError, "Missing development package sources"):
            self.check_tree("MIT")

    def test_git_prepare_and_recheck_use_the_same_commit(self):
        commit = "a" * 40
        with (tempfile.TemporaryDirectory() as directory,
              patch.dict(prepare.os.environ, clear=True),
              patch.object(prepare, "github_api", return_value={"object": {"sha": commit}}) as api,
              patch.object(prepare, "check_upstream", return_value="b" * 40) as check_upstream,
              patch.object(prepare, "render") as render):
            outputs = Path(directory) / "outputs"
            prepare.os.environ["GITHUB_OUTPUT"] = str(outputs)
            summary = Path(directory) / "summary"
            prepare.os.environ["GITHUB_STEP_SUMMARY"] = str(summary)
            with patch.object(sys, "argv", ["prepare.py", "git", "--scheduled"]):
                prepare.main()
            expected_summary = f"### Development package\n\n- Verified upstream commit: `{commit}`\n\n"
            self.assertEqual(summary.read_text(), expected_summary)
            self.assertIn(f"git_commit={commit}\n", outputs.read_text())
            self.assertIn("lock_sha=" + "b" * 40 + "\n", outputs.read_text())
            api.assert_called_once_with("git/ref/heads/main")
            check_upstream.assert_called_once_with(commit, development=True)
            self.assertIn("#branch=main", render.call_args.args[1])

            api.reset_mock()
            check_upstream.reset_mock()
            with (patch.dict(prepare.os.environ, {"VERIFIED_GIT_COMMIT": commit}),
                  patch.object(sys, "argv", ["prepare.py", "git", "--recheck"])):
                prepare.main()
            self.assertEqual(summary.read_text(), expected_summary)
            api.assert_not_called()
            check_upstream.assert_called_once_with(commit, development=True)

    def test_git_recheck_requires_a_commit(self):
        with (patch.dict(prepare.os.environ, clear=True),
              patch.object(sys, "argv", ["prepare.py", "git", "--recheck"]),
              self.assertRaisesRegex(ValueError, "full upstream Git commit")):
            prepare.main()
