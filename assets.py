"""Read paired JPEGs and validate the original assets without extracting archives."""

import csv
import hashlib
import re
import struct
import zlib
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parent
TABLES = {
    "choix-119.csv": ("latin-1", ";", 170, 2),
    "cookie_cats.csv": ("utf-8", ",", 90190, 5),
}
PNG_SIZES = {
    "banner_email.png": (1421, 410),
    "nda_email.png": (1421, 410),
    "fullstack.png": (1920, 1080),
    "java.png": (1920, 1080),
    "php.png": (1920, 1080),
    "python.png": (1920, 1080),
    "thunes.png": (1920, 1080),
    "googleletter.png": (1965, 2387),
    "yt-live-banner.png": (2268, 720),
}
SMALL, LARGE = "images-64.zip", "images-128.zip"
EXPECTED_FILES = set(TABLES) | set(PNG_SIZES) | {SMALL, LARGE}
PAIR_COUNT = 8545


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


def _paired_entries(small, large):
    left, right = _index(small), _index(large)
    if left.keys() != right.keys():
        raise ValueError(f"Unpaired JPEGs: {len(left.keys() ^ right.keys())}")
    for name in sorted(left):
        yield name, left[name], right[name]


def image_pairs(root=ROOT):
    """Yield (basename, JPEG bytes at 64px, JPEG bytes at 128px) in name order."""
    root = Path(root)
    with ZipFile(root / SMALL) as small, ZipFile(root / LARGE) as large:
        for name, left, right in _paired_entries(small, large):
            yield name, small.read(left), large.read(right)


def csv_rows(filename, root=ROOT):
    """Stream all rows, including any header, using the original CSV dialect."""
    encoding, delimiter, _, _ = TABLES[filename]
    with (Path(root) / filename).open(encoding=encoding, newline="") as source:
        yield from csv.reader(source, delimiter=delimiter, strict=True)


def _manifest(root):
    """Check completeness before opening any file named in the manifest."""
    path = root / "SHA256SUMS"
    if path.is_symlink():
        raise ValueError("Expected a local SHA256SUMS file")
    entries = {}
    with path.open(encoding="utf-8") as source:
        for number, line in enumerate(source, 1):
            digest, _, name = line.rstrip("\n").partition("  ")
            if name not in EXPECTED_FILES or not re.fullmatch(r"[a-fA-F0-9]{64}", digest):
                raise ValueError(f"Invalid manifest entry on line {number}")
            if name in entries:
                raise ValueError(f"Duplicate manifest entry: {name}")
            entries[name] = digest.lower()
    missing = EXPECTED_FILES.difference(entries)
    if missing:
        raise ValueError("Missing manifest entries: " + ", ".join(sorted(missing)))
    return entries


def _check_png(header, filename):
    # The first PNG chunk is always the 13-byte image header.
    if (len(header) != 33 or not header.startswith(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR")
            or zlib.crc32(header[12:29]) != int.from_bytes(header[29:], "big")):
        raise ValueError(f"Invalid PNG header: {filename}")
    if struct.unpack(">II", header[16:24]) != PNG_SIZES[filename]:
        raise ValueError(f"Unexpected PNG dimensions: {filename}")


def _verify_pairs(root):
    count = 0
    with ZipFile(root / SMALL) as small, ZipFile(root / LARGE) as large:
        for _, left, right in _paired_entries(small, large):
            for archive, entry in ((small, left), (large, right)):
                # Reading through EOF triggers the ZIP CRC check. The validator
                # does not need to keep an entire pair of inflated members.
                if entry.file_size <= 64 * 1024:
                    archive.read(entry)
                else:
                    with archive.open(entry) as stream:
                        while stream.read(64 * 1024):
                            pass
            count += 1
    if count != PAIR_COUNT:
        raise ValueError(f"Expected {PAIR_COUNT} complete JPEG pairs, found {count}")


def validate(root=ROOT):
    root = Path(root)
    for filename, expected in _manifest(root).items():
        path = root / filename
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Expected a local file: {filename}")
        checksum = hashlib.sha256()
        with path.open("rb") as source:
            if filename in PNG_SIZES:
                header = source.read(33)
                _check_png(header, filename)
                checksum.update(header)
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                checksum.update(chunk)
        if checksum.hexdigest() != expected:
            raise ValueError(f"Checksum mismatch: {filename}")
    for filename, (_, _, rows, columns) in TABLES.items():
        count = 0
        for count, values in enumerate(csv_rows(filename, root), start=1):
            if len(values) != columns:
                raise ValueError(f"Unexpected column count: {filename} row {count}")
        if count != rows:
            raise ValueError(f"Unexpected row count: {filename}")
    _verify_pairs(root)
    print(f"{len(EXPECTED_FILES)} checksums, PNG and CSV dimensions and {PAIR_COUNT} JPEG pairs verified.")


if __name__ == "__main__":
    try:
        validate()
    except (OSError, ValueError, BadZipFile, csv.Error, zlib.error) as error:
        raise SystemExit(f"Verification failed: {error}") from None
