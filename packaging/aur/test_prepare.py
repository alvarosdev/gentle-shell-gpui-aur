# SPDX-License-Identifier: 0BSD
"""Check which release files the scheduled workflow requests."""

import hashlib
import json
import sys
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

    def run_scheduled(self, published, published_digest):
        srcinfo = (f"pkgbase = {prepare.APP}-bin\n\tpkgver = {published}\n"
                   f"\tsha256sums = {published_digest}\n\tsha256sums = {self.digest}\n")
        responses = {self.api: self.release, self.aur: srcinfo.encode(),
                     f"{self.base}/SHA256SUMS": self.manifest,
                     f"{self.base}/{self.filename}": self.archive}

        def download(url, _limit):
            self.requests.append(url)
            return responses[url]

        with (patch.object(sys, "argv", self.args), patch.dict(prepare.os.environ, clear=True),
              patch.object(prepare, "download", side_effect=download),
              patch.object(prepare, "check_archive") as check_archive,
              patch.object(prepare, "render") as render):
            prepare.main()
        return check_archive, render

    def test_current_release_skips_downloads_and_render(self):
        archive, render = self.run_scheduled(self.version, self.digest)
        self.assertEqual(self.requests, [self.api, self.aur])
        archive.assert_not_called()
        render.assert_not_called()

    def test_new_release_checks_manifest_then_archive(self):
        archive, render = self.run_scheduled("9.9.0", "a" * 64)
        self.assertEqual(self.requests, [self.api, self.aur,
                                         f"{self.base}/SHA256SUMS", f"{self.base}/{self.filename}"])
        archive.assert_called_once_with(self.archive, self.version, self.digest)
        render.assert_called_once()

    def test_replacement_is_rejected_before_download(self):
        with self.assertRaisesRegex(ValueError, "published digest has changed"):
            self.run_scheduled(self.version, "a" * 64)
        self.assertEqual(self.requests, [self.api, self.aur])

    def test_downgrade_is_rejected_before_download(self):
        with self.assertRaisesRegex(ValueError, "older than the version published"):
            self.run_scheduled("10.10.0", self.digest)
        self.assertEqual(self.requests, [self.api, self.aur])
