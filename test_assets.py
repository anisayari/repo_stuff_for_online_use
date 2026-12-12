import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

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
