"""Crop, orientation and card checks (E5 task 2, R1).

Input: one scanner (or photo) image. Output: one upright card scaled to 300 dpi (CARD_H px tall), or a
status saying why there's no card to read: ``blank``, ``no_card_detected``, ``multiple_cards``,
``bad_shape`` (a blob that isn't card-shaped, typically two overlapping cards) or ``card_back``.

PaperStream's automatic size detection usually hands over an already-cropped card; then the image itself
is card-shaped and is used as is. Otherwise the card is found against the scanner background with OpenCV.
Turning a card that was fed upside down is left to the code reader, which tries both ends.
OpenCV and numpy are only in the Docker image (requirements-recognition.txt)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

CARD_RATIO = 63 / 88          # width / height of a standard card
RATIO_TOL = 0.12              # PaperStream crops and sleeves add a few mm
CARD_H = 1040                 # 88 mm at 300 dpi (same as code.CARD_H)
CARD_W = round(CARD_H * CARD_RATIO)


@dataclass
class Detected:
    status: str                       # ok | blank | no_card_detected | multiple_cards | bad_shape | card_back
    card: object | None = None        # PIL image, upright portrait CARD_W×CARD_H, when status == ok
    notes: list[str] = field(default_factory=list)


def _ratio_ok(w: float, h: float) -> bool:
    r = min(w, h) / max(w, h)
    return abs(r - CARD_RATIO) <= RATIO_TOL * CARD_RATIO


def detect(img, game_id: str | None = None, backs_dir: Path | None = None) -> Detected:
    import cv2
    import numpy as np
    from PIL import Image

    rgb = np.asarray(img.convert("RGB"))
    h0, w0 = rgb.shape[:2]
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    if float(gray.std()) < 6:
        return Detected("blank")
    # Pre-cropped by PaperStream: the image is card-shaped and isn't mostly background. (An A4 page is almost
    # card-shaped too, so the background share decides: a card on a page leaves ~80 % background.)
    border = np.concatenate([gray[:8].ravel(), gray[-8:].ravel(), gray[:, :8].ravel(), gray[:, -8:].ravel()])
    bg_share = float((np.abs(gray.astype(np.int16) - float(np.median(border))) <= 35).mean())
    if _ratio_ok(w0, h0) and bg_share < 0.5:
        card = Image.fromarray(rgb)
        if w0 > h0:
            card = card.rotate(90, expand=True)
        return _finish(card.resize((CARD_W, CARD_H), Image.LANCZOS), game_id, backs_dir, ["pre_cropped"])
    # Find the card(s) on the background: downscale, mask everything that differs from the border colour.
    scale = 1600 / max(w0, h0) if max(w0, h0) > 1600 else 1.0
    small = cv2.resize(gray, (round(w0 * scale), round(h0 * scale)), interpolation=cv2.INTER_AREA)
    border = np.concatenate([small[:6].ravel(), small[-6:].ravel(), small[:, :6].ravel(), small[:, -6:].ravel()])
    bg = float(np.median(border))
    mask = (np.abs(small.astype(np.int16) - bg) > 35).astype(np.uint8) * 255
    edges = cv2.Canny(cv2.GaussianBlur(small, (5, 5), 0), 40, 120)
    mask = cv2.morphologyEx(cv2.bitwise_or(mask, edges), cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    area_img = small.shape[0] * small.shape[1]
    blobs = [c for c in contours if cv2.contourArea(c) > area_img * 0.02]
    if not blobs:
        return Detected("no_card_detected")
    blobs.sort(key=lambda c: -cv2.contourArea(c))
    rects = [cv2.minAreaRect(c) for c in blobs]
    big = rects[0][1][0] * rects[0][1][1]
    cards = [r for r in rects if r[1][0] * r[1][1] >= big * 0.4]
    if len(cards) > 1:
        return Detected("multiple_cards", notes=[f"{len(cards)} objetos"])
    (cx, cy), (rw, rh), angle = cards[0]
    solidity = cv2.contourArea(blobs[0]) / max(1.0, rw * rh)
    if solidity < 0.9:            # an L or a step: two cards overlapping, or a bent card
        return Detected("bad_shape", notes=[f"forma irregular ({solidity:.2f})"])
    if not _ratio_ok(rw, rh):
        return Detected("bad_shape", notes=[f"proporción {min(rw, rh) / max(rw, rh):.2f}"])
    box = cv2.boxPoints(((cx / scale, cy / scale), (rw / scale, rh / scale), angle)).astype(np.float32)
    # order corners tl, tr, br, bl
    s, d = box.sum(1), np.diff(box, axis=1).ravel()
    tl, br, tr, bl = box[np.argmin(s)], box[np.argmax(s)], box[np.argmin(d)], box[np.argmax(d)]
    wide = np.linalg.norm(tr - tl) > np.linalg.norm(bl - tl)
    dst_w, dst_h = (CARD_H, CARD_W) if wide else (CARD_W, CARD_H)
    m = cv2.getPerspectiveTransform(np.array([tl, tr, br, bl], np.float32),
                                    np.array([[0, 0], [dst_w - 1, 0], [dst_w - 1, dst_h - 1], [0, dst_h - 1]], np.float32))
    warped = Image.fromarray(cv2.warpPerspective(rgb, m, (dst_w, dst_h), flags=cv2.INTER_LANCZOS4))
    if wide:
        warped = warped.rotate(90, expand=True)
    return _finish(warped, game_id, backs_dir, [f"girada {angle:.1f}°"] if 1 < abs(angle) % 90 < 89 else [])


def _hist(img):
    """Small colour signature: 8×8×8 RGB histogram of the centre, normalised."""
    import numpy as np
    a = np.asarray(img.convert("RGB").resize((96, 134)))[10:-10, 10:-10].reshape(-1, 3) // 32
    h = np.bincount(a[:, 0] * 64 + a[:, 1] * 8 + a[:, 2], minlength=512).astype(np.float32)
    return h / h.sum()


def is_back(card, game_id: str | None, backs_dir: Path | None) -> bool:
    """Compare with the game's card back (``<backs_dir>/<game>.jpg``, one scan of a back, upright).
    Histogram intersection, both orientations look the same at this size. No reference → never a back."""
    if not game_id or backs_dir is None:
        return False
    ref = backs_dir / f"{game_id}.jpg"
    if not ref.exists():
        return False
    import numpy as np
    from PIL import Image
    return float(np.minimum(_hist(card), _hist(Image.open(ref))).sum()) > 0.75


def _finish(card, game_id, backs_dir, notes) -> Detected:
    if is_back(card, game_id, backs_dir):
        return Detected("card_back", notes=notes)
    return Detected("ok", card=card, notes=notes)
