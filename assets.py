"""Read paired JPEGs and validate the original assets without extracting archives."""

import csv
import hashlib
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent


def _index(archive):
    index = {}
    for entry in archive.infolist():
        path = PurePosixPath(entry.filename)
        if entry.is_dir() or "__MACOSX" in path.parts or path.suffix.lower() != ".jpg":
            continue
        if entry.file_size == 0:
            continue
        if path.name in index:
            raise ValueError(f"Duplicate JPEG name in {archive.filename}: {path.name}")
        index[path.name] = entry
    return index


def image_pairs(root=ROOT):
    """Yield (basename, JPEG bytes at 64px, JPEG bytes at 128px) in name order."""
    root = Path(root)
    with ZipFile(root / "images-64.zip") as small, ZipFile(root / "images-128.zip") as large:
        left, right = _index(small), _index(large)
        if left.keys() != right.keys():
            raise ValueError(f"Unpaired JPEGs: {len(left.keys() ^ right.keys())}")
        for name in sorted(left):
            yield name, small.read(left[name]), large.read(right[name])


def csv_rows(filename, root=ROOT):
    """Stream all rows, including any header, using the original CSV dialect."""
    encoding, delimiter = {
        "choix-119.csv": ("latin-1", ";"),
        "cookie_cats.csv": ("utf-8", ","),
    }[filename]
    with (Path(root) / filename).open(encoding=encoding, newline="") as source:
        yield from csv.reader(source, delimiter=delimiter, strict=True)


def validate(root=ROOT):
    root = Path(root)
    for line in (root / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        expected, filename = line.split("  ", 1)
        checksum = hashlib.sha256()
        with (root / filename).open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                checksum.update(chunk)
        if checksum.hexdigest() != expected:
            raise ValueError(f"Checksum mismatch: {filename}")
    for filename, rows, columns in (("choix-119.csv", 170, 2), ("cookie_cats.csv", 90190, 5)):
        count = 0
        for count, values in enumerate(csv_rows(filename, root), start=1):
            if len(values) != columns:
                raise ValueError(f"Unexpected column count: {filename} row {count}")
        if count != rows:
            raise ValueError(f"Unexpected row count: {filename}")
    if sum(1 for _ in image_pairs(root)) != 8545:
        raise ValueError("Expected 8545 complete JPEG pairs")
    print("Checksums, CSV shapes and 8545 JPEG pairs verified.")


if __name__ == "__main__":
    validate()
