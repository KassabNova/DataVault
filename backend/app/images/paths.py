"""E7 storage layout. Originals are content-addressed by sha256 and never modified.

    <images_dir>/originals/<source>/<sha[0:2]>/<sha[2:4]>/<sha256>.<ext>
    <images_dir>/variants/<variant>/<sha[0:2]>/<sha[2:4]>/<sha256>.webp
    <images_dir>/manifests/originals-<UTC date>.tsv
    <images_dir>/tmp/
Served by nginx under /images/ (tmp and manifests are not served)."""
from __future__ import annotations

import re
from pathlib import Path

from app.config import settings

SHA_RE = re.compile(r"^[0-9a-f]{64}$")
EXTS = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "image/gif": "gif"}
URL_PREFIX = "/images"


def root() -> Path:
    return Path(settings.images_dir) if settings.images_dir else Path(settings.data_dir) / "images"


def tmp_dir() -> Path:
    return root() / "tmp"


def _rel_original(source: str, sha: str, ext: str) -> str:
    if not SHA_RE.match(sha) or not re.match(r"^[a-z0-9_-]{1,30}$", source) or ext not in EXTS.values():
        raise ValueError("bad image key")
    return f"originals/{source}/{sha[:2]}/{sha[2:4]}/{sha}.{ext}"


def _rel_variant(variant: str, sha: str) -> str:
    if not SHA_RE.match(sha) or not re.match(r"^[a-z0-9_]{1,20}$", variant):
        raise ValueError("bad image key")
    return f"variants/{variant}/{sha[:2]}/{sha[2:4]}/{sha}.webp"


def original_path(source: str, sha: str, ext: str) -> Path:
    return root() / _rel_original(source, sha, ext)


def variant_path(variant: str, sha: str) -> Path:
    return root() / _rel_variant(variant, sha)


def original_url(source: str, sha: str, ext: str) -> str:
    return f"{URL_PREFIX}/{_rel_original(source, sha, ext)}"


def variant_url(variant: str, sha: str) -> str:
    return f"{URL_PREFIX}/{_rel_variant(variant, sha)}"
