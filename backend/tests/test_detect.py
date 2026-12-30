"""E5 task 2: crop and card checks on synthetic images and the real scans. Needs OpenCV (Docker image):
    docker compose run --rm --no-deps -v $PWD/backend/tests:/app/tests -v $PWD/backend/data/scans/processed:/scans:ro \
        backend sh -c "pip install -q pytest pytest-asyncio && python -m pytest -q tests/test_detect.py -p no:cacheprovider"
"""
from pathlib import Path

import pytest

cv2 = pytest.importorskip("cv2")
from PIL import Image, ImageDraw  # noqa: E402

from app.recognition.detect import CARD_H, CARD_W, detect  # noqa: E402


def _card(w=630, h=880, rot=0, color=(40, 90, 160)):
    c = Image.new("RGB", (w, h), color)
    d = ImageDraw.Draw(c)
    d.rectangle((30, 30, w - 30, h // 2), fill=(200, 180, 60))
    d.rectangle((30, h - 120, w // 2, h - 60), fill=(250, 250, 250))
    return c.rotate(rot, expand=True, fillcolor=(255, 255, 255))


def _page(*cards, size=(2480, 3508), bg=(255, 255, 255)):
    page = Image.new("RGB", size, bg)
    x = 200
    for c in cards:
        page.paste(c, (x, 300))
        x += c.width + 300
    return page


def test_full_page_with_one_card():
    r = detect(_page(_card()))
    assert r.status == "ok" and r.card.size == (CARD_W, CARD_H)


def test_skewed_card_is_straightened():
    r = detect(_page(_card(rot=7)))
    assert r.status == "ok" and r.card.size == (CARD_W, CARD_H) and r.notes


def test_sideways_card_becomes_portrait():
    r = detect(_page(_card(w=880, h=630)))
    assert r.status == "ok" and r.card.size == (CARD_W, CARD_H)


def test_two_cards_blank_and_overlap():
    assert detect(_page(_card(), _card())).status == "multiple_cards"
    assert detect(Image.new("RGB", (2480, 3508), (255, 255, 255))).status == "blank"
    overlap = _page(_card())
    overlap.paste(_card(), (520, 700))      # second card half on top of the first: one blob, wrong shape
    assert detect(overlap).status in ("bad_shape", "multiple_cards")


def test_precropped_and_black_background():
    assert detect(_card(w=745, h=1040)).status == "ok"                       # PaperStream crop
    assert detect(_page(_card(color=(230, 200, 40)), bg=(10, 10, 10))).status == "ok"


def test_card_back(tmp_path):
    back = _card(color=(120, 70, 30))
    back.save(tmp_path / "mtg.jpg")
    assert detect(_page(back), "mtg", tmp_path).status == "card_back"
    assert detect(_page(_card()), "mtg", tmp_path).status == "ok"


@pytest.mark.skipif(not Path("/scans").exists(), reason="real scans mounted at /scans only in the Docker run")
def test_real_scans():
    for f in sorted(Path("/scans").glob("*.png")):
        r = detect(Image.open(f))
        assert r.status == "ok" and r.card.size == (CARD_W, CARD_H), f.name
