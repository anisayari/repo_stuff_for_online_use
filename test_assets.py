import hashlib
import io
import struct
import tempfile
import unittest
import zlib
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from zipfile import BadZipFile, ZipFile

import assets
from assets import csv_rows, image_pairs


class AssetTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def archive(self, size, items):
        with ZipFile(self.root / f"images-{size}.zip", "w") as archive:
            for name, body in items:
                archive.writestr(name, body)

    def test_pairs_by_name_and_filters_metadata_and_empty_files(self):
        self.archive(64, [("small/b.jpg", b"B"), ("small/a.jpg", b"A")])
        self.archive(128, [("big/a.jpg", b"AA"), ("big/empty.jpg", b""),
                           ("__MACOSX/._a.jpg", b"ignored"), ("big/b.jpg", b"BB")])
        self.assertEqual(list(image_pairs(self.root)),
                         [("a.jpg", b"A", b"AA"), ("b.jpg", b"B", b"BB")])

    def test_one_sided_pair_or_duplicate_is_an_error(self):
        self.archive(64, [("a.jpg", b"A")])
        self.archive(128, [])
        with self.assertRaisesRegex(ValueError, "Unpaired"):
            list(image_pairs(self.root))
        self.archive(128, [("one/a.jpg", b"A"), ("two/a.jpg", b"B")])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            list(image_pairs(self.root))

    def test_csv_encoding_and_quoted_delimiter(self):
        name = "choix-119.csv"
        (self.root / name).write_bytes('été;"un;deux"\r\n'.encode("latin-1"))
        self.assertEqual(list(csv_rows(name, self.root)), [["été", "un;deux"]])

    def manifest(self, names):
        path = self.root / "SHA256SUMS"
        path.write_text("".join(f"{'0' * 64}  {name}\n" for name in names), encoding="utf-8")
        return path

    def test_incomplete_or_ambiguous_manifest_fails_before_reading_any_asset(self):
        names = sorted(assets.EXPECTED_FILES)
        self.assertEqual(len(names), 13)
        for entries, error in (
            ([], "Missing"),
            (names[:-1], "Missing"),
            (names + names[:1], "Duplicate"),
            (names + ["extra.png"], "Invalid"),
            (names + ["../php.png"], "Invalid"),
        ):
            with self.subTest(entries=entries):
                self.manifest(entries)
                with self.assertRaisesRegex(ValueError, error):
                    assets.validate(self.root)
        path = self.manifest(names)
        path.write_text(path.read_text().replace("0", "x", 1))
        with self.assertRaisesRegex(ValueError, "Invalid"):
            assets.validate(self.root)

    def test_redirected_asset_is_rejected(self):
        self.manifest(["php.png", *sorted(assets.EXPECTED_FILES - {"php.png"})])
        original = self.root / "example"
        original.touch()
        try:
            (self.root / "php.png").symlink_to(original)
        except OSError as exc:
            self.skipTest(str(exc))
        with self.assertRaisesRegex(ValueError, "Expected a local file"):
            assets.validate(self.root)

    @staticmethod
    def header(width, height):
        data = b"IHDR" + struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
        return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + data + struct.pack(">I", zlib.crc32(data))

    def test_rejects_bad_png_dimensions_and_header_crc(self):
        valid = self.header(1920, 1080)
        assets._check_png(valid, "php.png")
        for bad in (b"", valid[:-1], valid[:-1] + bytes([valid[-1] ^ 1]), self.header(1080, 1920)):
            with self.assertRaises(ValueError):
                assets._check_png(bad, "php.png")

    def test_validation_checks_crc_at_end_of_large_members(self):
        payload = b"q" * (64 * 1024 + 8)
        self.archive(64, [("sample.jpg", payload)])
        self.archive(128, [("sample.jpg", b"pair")])
        path = self.root / assets.SMALL
        path.write_bytes(path.read_bytes().replace(payload, payload[:-1] + b"X", 1))
        with self.assertRaises(BadZipFile):
            assets._verify_pairs(self.root)

    def test_full_verification_uses_all_thirteen_files(self):
        for name, sizes in assets.PNG_SIZES.items():
            (self.root / name).write_bytes(self.header(*sizes))
        for name, (encoding, delimiter, rows, columns) in assets.TABLES.items():
            row = delimiter.join(["sample"] * columns) + "\n"
            (self.root / name).write_text(row * rows, encoding=encoding)
        for size in (64, 128):
            self.archive(size, [("sample.jpg", b"sample")])
        lines = []
        for name in sorted(assets.EXPECTED_FILES):
            digest = hashlib.sha256((self.root / name).read_bytes()).hexdigest()
            lines.append(f"{digest}  {name}\n")
        (self.root / "SHA256SUMS").write_text("".join(lines))
        with patch.object(assets, "PAIR_COUNT", 1), redirect_stdout(io.StringIO()) as output:
            assets.validate(self.root)
            self.assertIn("13 checksums", output.getvalue())
            (self.root / "choix-119.csv").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "Checksum mismatch"):
                assets.validate(self.root)
