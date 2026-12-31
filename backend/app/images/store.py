"""E7 R4: validate a download and keep it as a content-addressed original (never overwritten)."""
from __future__ import annotations

import io
import os
from dataclasses import dataclass
from pathlib import Path

from app.images import paths

MIN_SIDE = 100
MAX_BYTES = 30 * 1024 * 1024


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
