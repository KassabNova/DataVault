"""E7 task 1: data directory and content-addressed paths."""
import subprocess
from pathlib import Path

import pytest

from app.config import settings
from app.images import paths

SHA = "ab" + "c" * 62


def test_root_follows_settings(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "images_dir", None)
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    assert paths.root() == tmp_path / "images"
    monkeypatch.setattr(settings, "images_dir", tmp_path / "big")
    assert paths.root() == tmp_path / "big"
    assert paths.original_path("scryfall", SHA, "png") == tmp_path / "big" / "originals/scryfall/ab/cc" / f"{SHA}.png"
    assert paths.variant_url("thumb", SHA) == f"/images/variants/thumb/ab/cc/{SHA}.webp"
    for bad in (("scryfall", "../x", "png"), ("scry/../", SHA, "png"), ("scryfall", SHA, "exe")):
        with pytest.raises(ValueError):
            paths.original_path(*bad)


def test_compose_mounts_images_for_both_services():
    root = Path(__file__).resolve().parents[2]
    try:
        out = subprocess.run(["docker", "compose", "config"], cwd=root, capture_output=True, text=True, timeout=60)
    except FileNotFoundError:
        pytest.skip("docker not installed")
    assert out.returncode == 0, out.stderr
    assert "/app/data/images" in out.stdout and "/srv/images" in out.stdout
