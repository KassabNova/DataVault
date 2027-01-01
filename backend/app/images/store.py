"""E7 R4: validate a download and keep it as a content-addressed original (never overwritten).

D14: sources in ARCHIVE_WEBP are not kept byte-exact. Scryfall PNGs (~930 KB) are re-encoded once, on download, as
WebP at the same size (quality 90, ~125 KB), which cuts the MTG mirror from ~100 GB to ~13 GB. The file is still
named by the sha256 of what the source sent (so re-checks, placeholders and dedup work as before); the version
records the stored file's own hash in `stored_sha256` and the downloaded size in `source_bytes`."""
from __future__ import annotations

import io
import os
from dataclasses import dataclass
from pathlib import Path

from app.images import paths

MIN_SIDE = 100
MAX_BYTES = 30 * 1024 * 1024


ARCHIVE_WEBP = {"scryfall": 90}      # source -> WebP quality for the kept copy


class InvalidImage(ValueError):
    pass


@dataclass
class Checked:
    width: int
    height: int
    content_type: str
    ext: str


def check(data: bytes, content_type: str | None) -> Checked:
    """HTTP gave an image type, it decodes, and it's at least 100×100."""
    from PIL import Image, UnidentifiedImageError
    ctype = (content_type or "").split(";")[0].strip().lower()
    if not ctype.startswith("image/"):
        raise InvalidImage(f"no es imagen ({ctype or 'sin tipo'})")
    try:
        with Image.open(io.BytesIO(data)) as im:
            fmt = (im.format or "").lower()
            im.verify()
        with Image.open(io.BytesIO(data)) as im:
            im.load()                                   # catches truncated files verify() lets through
            w, h = im.size
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as e:
        raise InvalidImage(f"no se puede leer: {e}") from None
    ext = {"jpeg": "jpg", "png": "png", "webp": "webp", "gif": "gif"}.get(fmt)
    if ext is None:
        raise InvalidImage(f"formato no soportado ({fmt})")
    if w < MIN_SIDE or h < MIN_SIDE:
        raise InvalidImage(f"muy chica ({w}×{h})")
    real_type = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp", "gif": "image/gif"}[ext]
    return Checked(w, h, real_type, ext)


def keep(tmp: Path, source: str, sha: str, ext: str) -> Path:
    """Move the checked tmp file to its final content-addressed name. If that file already exists it is the same
    content (same sha256), so it is left alone and the tmp file is dropped: nothing is ever overwritten."""
    final = paths.original_path(source, sha, ext)
    final.parent.mkdir(parents=True, exist_ok=True)
    if final.exists():
        tmp.unlink(missing_ok=True)
        return final
    try:
        os.link(tmp, final)                             # atomic, and fails instead of replacing an existing file
    except FileExistsError:
        pass
    except OSError:
        if not final.exists():
            os.replace(tmp, final)                      # filesystems without hard links; same directory tree, atomic
    tmp.unlink(missing_ok=True)
    return final


@dataclass
class Archived:
    tmp: Path
    ext: str
    content_type: str
    bytes: int
    sha256: str


def archive_webp(tmp: Path, quality: int) -> Archived:
    """Re-encode a checked download as WebP next to it (same pixels size, alpha kept). Drops the input. CPU only."""
    import hashlib
    from PIL import Image
    out = tmp.with_suffix(".webp.part")
    with Image.open(tmp) as im:
        im.load()
        im = im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB")
        im.save(out, "WEBP", quality=quality, method=4)
    tmp.unlink(missing_ok=True)
    data = out.read_bytes()
    return Archived(out, "webp", "image/webp", len(data), hashlib.sha256(data).hexdigest())
