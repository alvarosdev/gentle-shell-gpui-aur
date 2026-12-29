# SPDX-License-Identifier: 0BSD
"""Test release contents independently of the hashes supplied by GitHub."""
import contextlib
import gzip
import hashlib
import io
from pathlib import Path
import struct
import tarfile
import unittest
import zlib

import prepare


def png_icon():
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", 512, 512, 8, 0, 0, 0, 0)
    pixels = zlib.compress(bytes(513 * 512))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", pixels) + chunk(b"IEND", b"")


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        self.version = "1.0.0"
        self.folder = f"{prepare.APP}-{self.version}"
        # Use a real, small x86_64 ELF on the Linux build runner. Never execute it.
        self.elf = Path("/usr/bin/true").read_bytes()
        self.extra = []
        self.files = {
            prepare.APP: self.elf,
            "gentle-shell-server": self.elf,
            f"{prepare.APP}.desktop": (f"[Desktop Entry]\nType=Application\nName=Example\n"
                                      f"Icon={prepare.APP}\nExec={prepare.APP} %f\n").encode(),
            f"{prepare.APP}.png": png_icon(),
        }

    def archive(self):
        output = io.BytesIO()
        with tarfile.open(fileobj=output, mode="w:gz") as tar:
            for name, content in self.files.items():
                entry = tarfile.TarInfo(f"{self.folder}/{name}")
                entry.mode = 0o755
                entry.size = len(content)
                tar.addfile(entry, io.BytesIO(content))
            for name, fields in self.extra:
                entry = tarfile.TarInfo(name)
                for field, value in fields.items():
                    setattr(entry, field, value)
                tar.addfile(entry, io.BytesIO(bytes(entry.size)))
        return output.getvalue()

    def check(self, data):
        prepare.check_archive(data, self.version, hashlib.sha256(data).hexdigest())

    def test_expected_layout(self):
        self.check(self.archive())

    def test_corrupt_download(self):
        with self.assertRaisesRegex(ValueError, "checksum"):
            prepare.check_archive(self.archive(), self.version, "0" * 64)

    def test_missing_gzip_footer(self):
        with self.assertRaises(EOFError):
            self.check(self.archive()[:-8])

    def test_invalid_gzip_crc(self):
        data = bytearray(self.archive())
        data[-8] ^= 1
        with self.assertRaises(gzip.BadGzipFile):
            self.check(data)

    def test_missing_tar_end(self):
        raw = gzip.decompress(self.archive())
        with self.assertRaises((ValueError, tarfile.TarError)):
            self.check(gzip.compress(raw.rstrip(b"\0")))

    def test_hidden_data_after_tar_end(self):
        with self.assertRaisesRegex(ValueError, "after tar end"):
            self.check(self.archive() + gzip.compress(b"unexpected"))

    def test_truncated_png(self):
        self.files[f"{prepare.APP}.png"] = png_icon()[:-12]
        with self.assertRaisesRegex(ValueError, "PNG"):
            self.check(self.archive())

    def test_truncated_executable(self):
        for length in (20, 64, 1024):
            with self.subTest(length=length), self.assertRaisesRegex(ValueError, "ELF"):
                self.files[prepare.APP] = self.elf[:length]
                self.check(self.archive())

    def test_wrong_architecture(self):
        self.files["gentle-shell-server"] = self.elf[:18] + b"\xb7\x00" + self.elf[20:]
        with self.assertRaisesRegex(ValueError, "x86_64"):
            self.check(self.archive())

    def test_invalid_resources(self):
        for suffix in ("png", "desktop"):
            with self.subTest(suffix=suffix), self.assertRaises(ValueError):
                name = f"{prepare.APP}.{suffix}"
                original = self.files[name]
                self.files[name] = b"?"
                data = self.archive()
                self.files[name] = original
                self.check(data)

    def test_missing_file(self):
        del self.files["gentle-shell-server"]
        self.extra = [(f"{self.folder}/README.md", {})]
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            self.check(self.archive())

    def test_harmless_extra_files_are_reported(self):
        self.extra = [(self.folder, {"type": tarfile.DIRTYPE}),
                      (f"{self.folder}/docs", {"type": tarfile.DIRTYPE, "mode": 0o755}),
                      (f"{self.folder}/docs/README.md", {"size": 5}),
                      (f"{self.folder}/##[error]x", {})]
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.check(self.archive())
        self.assertEqual(output.getvalue(), (
            f"Ignored extra release entries: '{self.folder}/docs', '{self.folder}/docs/README.md', "
            f"'{self.folder}/\\x23\\x23[error]x'\n"))

    def test_unsafe_extra_entries(self):
        inside = f"{self.folder}/extra"
        for name, fields in [
            (inside, {"type": tarfile.SYMTYPE, "linkname": "/etc/passwd"}),
            (inside, {"type": tarfile.LNKTYPE, "linkname": f"{self.folder}/{prepare.APP}"}),
            (inside, {"type": tarfile.CHRTYPE}),
            (inside, {"type": tarfile.FIFOTYPE}),
            (inside, {"mode": 0o4755}),
            (inside, {"mode": 0o2755}),
            ("extra", {}),
            (f"{self.folder}-other/extra", {}),
            (f"/{inside}", {}),
            (f"{self.folder}/../extra", {}),
            (f"{self.folder}/./extra", {}),
            (f"{self.folder}//extra", {}),
            (f"{self.folder}/\n::error::x", {}),
            (f"{self.folder}/é", {}),
            (f"{self.folder}/{'x' * 100}", {}),
            # tarfile and bsdtar resolve these to different names or sizes.
            (inside, {"pax_headers": {"GNU.sparse.name": f"{self.folder}/{prepare.APP}", "path": inside}}),
            (inside, {"size": 1536, "pax_headers": {"size": "1_536"}}),
            (f"{self.folder}/{prepare.APP}", {}),
            (f"{self.folder}/{prepare.APP}", {"type": tarfile.DIRTYPE}),
            (f"{self.folder}/{prepare.APP}/extra", {}),
        ]:
            with self.subTest(name=name, fields=fields), self.assertRaisesRegex(ValueError, "Unexpected"):
                self.extra = [(name, fields)]
                self.check(self.archive())

    def test_duplicate_and_excessive_entries(self):
        for extra in ([(f"{self.folder}/extra", {})] * 2,
                      [(f"{self.folder}/{number}", {}) for number in range(prepare.MAX_ENTRIES)]):
            with self.subTest(count=len(extra)), self.assertRaisesRegex(ValueError, "Unexpected"):
                self.extra = extra
                self.check(self.archive())

    def test_oversized_extra_file(self):
        entry = tarfile.TarInfo(f"{self.folder}/extra")
        entry.size = 256 * 2**20 + 1
        with (tarfile.open(fileobj=io.BytesIO(entry.tobuf())) as tar,
              self.assertRaisesRegex(ValueError, "Unexpected")):
            prepare.check_members(tar, self.version)

    def test_ambiguous_raw_headers(self):
        entry = tarfile.TarInfo(f"{self.folder}/extra")
        entry.size = 1024
        raw = gzip.decompress(self.archive()).rstrip(b"\0")
        raw += bytes(-len(raw) % 512)
        for name, offset, field in (
            ("size", 124, b"2_000\0".ljust(12, b"\0")),
            ("mode", 100, b"4755\0".ljust(8, b"\0")),
            ("uid", 108, b"1_1\0".ljust(8, b"\0")),
            ("gid", 116, b"1_1\0".ljust(8, b"\0")),
            ("mtime", 136, b"1_1\0".ljust(12, b"\0")),
            ("prefix", 345, b"other"),
            ("link", 157, b"/etc/passwd"),
            ("type", 156, b"7"),
        ):
            header = bytearray(entry.tobuf(tarfile.USTAR_FORMAT))
            header[offset:offset + len(field)] = field
            header[148:156] = b" " * 8
            header[148:156] = b"%06o\0 " % sum(header)
            with self.subTest(name), self.assertRaisesRegex(ValueError, "Unexpected"):
                self.check(gzip.compress(raw + header + bytes(4096)))

    def test_expected_files_reject_setuid(self):
        entry = tarfile.TarInfo(f"{self.folder}/{prepare.APP}")
        entry.mode = 0o4755
        with (tarfile.open(fileobj=io.BytesIO(entry.tobuf())) as tar,
              self.assertRaisesRegex(ValueError, "Unexpected archive header")):
            prepare.check_members(tar, self.version)

    def test_global_pax_header(self):
        output = io.BytesIO()
        with tarfile.open(fileobj=output, mode="w", pax_headers={"path": f"{self.folder}/extra"}) as tar:
            tar.addfile(tarfile.TarInfo(f"{self.folder}/{prepare.APP}"))
        with self.assertRaisesRegex(ValueError, "Unexpected"):
            self.check(gzip.compress(output.getvalue()))
