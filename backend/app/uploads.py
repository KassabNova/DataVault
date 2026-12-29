"""Image uploads: content sniffing (not the file name or the client's content type) and safe names."""
import re
import secrets

_MAGIC = ((b"\xff\xd8\xff", "jpg"), (b"\x89PNG\r\n\x1a\n", "png"))
NAME = re.compile(r"^[0-9a-f]{32}\.(jpg|png|webp)$")
MEDIA = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}


def image_kind(head: bytes) -> str | None:
    for magic, ext in _MAGIC:
        if head.startswith(magic):
            return ext
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


def new_name(ext: str) -> str:
    return f"{secrets.token_hex(16)}.{ext}"
