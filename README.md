# Online assets

Verify the 13 original files locally with `python assets.py` (Python 3.8+,
standard library only). It checks SHA-256, CSV dimensions, ZIP member checksums
for paired images and matching JPEG names. Run `python -m unittest -v` for the
reader tests. On Linux, `sha256sum -c SHA256SUMS` checks the original files
independently.

## Paired images

`images-64.zip` and `images-128.zip` contain **8,545 matching JPEG pairs**.
The larger archive also has three empty JPEG entries. Both include macOS
metadata. Pair by basename after filtering, since ZIP positions can differ.

```python
from assets import image_pairs

for name, small_bytes, large_bytes in image_pairs():
    print(name, len(small_bytes), len(large_bytes))
    break
```

The iterator reads one pair at a time without extracting files. It rejects
duplicate basenames or unmatched images. The returned bytes are compressed
JPEG data (64 × 64 and 128 × 128 respectively).

## Tables

`csv_rows(filename)` streams all rows, preserving headers and string values.

| File | Encoding | Separator | Rows in file | Columns |
| --- | --- | --- | ---: | ---: |
| `choix-119.csv` | ISO-8859-1 | semicolon | 170 | 2 |
| `cookie_cats.csv` | UTF-8 | comma | 90,190 | 5 |

## PNG dimensions

| Files | Width × height |
| --- | --- |
| `banner_email.png`, `nda_email.png` | 1421 × 410 |
| `fullstack.png`, `java.png`, `php.png`, `python.png`, `thunes.png` | 1920 × 1080 |
| `googleletter.png` | 1965 × 2387 |
| `yt-live-banner.png` | 2268 × 720 |
