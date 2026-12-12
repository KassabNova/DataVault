"""Preprocessing for scanned card images: detect card region, crop, and extract text."""
import logging
from io import BytesIO

from PIL import Image, ImageFilter

logger = logging.getLogger(__name__)


def preprocess_scan(image_bytes: bytes, game_id: str | None = None) -> tuple[bytes, dict]:
    """
    Detect card in a full-page scan, crop it, and return the cropped image.
    Returns (cropped_image_bytes, debug_info).
    """
    img = Image.open(BytesIO(image_bytes))
    debug = {"original_size": img.size, "format": img.format}

    # Convert to RGB if needed
    if img.mode != "RGB":
        img = img.convert("RGB")

    # Strategy: find the card as a rectangular region against the scanner background
    # Scanner backgrounds are typically white or black. Card is a colored rectangle.
    # We'll find the bounding box of non-background pixels.

    # Convert to grayscale for detection
    gray = img.convert("L")
    width, height = gray.size

    # Determine background color (sample corners)
    corners = [
        gray.getpixel((5, 5)),
        gray.getpixel((width - 5, 5)),
        gray.getpixel((5, height - 5)),
        gray.getpixel((width - 5, height - 5)),
    ]
    bg_val = sum(corners) // len(corners)
    is_dark_bg = bg_val < 128
    debug["background"] = "dark" if is_dark_bg else "light"

    # Threshold: find pixels that differ significantly from background
    threshold = 40
    pixels = list(gray.getdata())

    # Find bounding box of card region
    min_x, min_y, max_x, max_y = width, height, 0, 0
    for y in range(height):
        for x in range(width):
            px = pixels[y * width + x]
            diff = abs(px - bg_val)
            if diff > threshold:
                min_x = min(min_x, x)
                min_y = min(min_y, y)
                max_x = max(max_x, x)
                max_y = max(max_y, y)

    # Add small padding
    pad = 10
    min_x = max(0, min_x - pad)
    min_y = max(0, min_y - pad)
    max_x = min(width, max_x + pad)
    max_y = min(height, max_y + pad)

    crop_w = max_x - min_x
    crop_h = max_y - min_y
    debug["crop_box"] = (min_x, min_y, max_x, max_y)
    debug["crop_size"] = (crop_w, crop_h)

    # Only crop if we found a reasonable card-sized region
    if crop_w > 50 and crop_h > 50 and crop_w < width * 0.95 and crop_h < height * 0.95:
        cropped = img.crop((min_x, min_y, max_x, max_y))
        debug["cropped"] = True
    else:
        # Couldn't detect card - use center crop
        cx, cy = width // 2, height // 2
        cw, ch = int(width * 0.35), int(height * 0.45)
        cropped = img.crop((cx - cw, cy - ch, cx + cw, cy + ch))
        debug["cropped"] = False
        debug["fallback"] = "center_crop"

    # Detect orientation - if card is landscape (wider than tall), rotate to portrait
    is_landscape = crop_w > crop_h * 1.2
    if is_landscape:
        cropped = cropped.rotate(90, expand=True)
        debug["rotated"] = True
    else:
        debug["rotated"] = False

    # Resize to max 800px tall
    max_h = 800
    if cropped.height > max_h:
        ratio = max_h / cropped.height
        cropped = cropped.resize((int(cropped.width * ratio), max_h), Image.Resampling.LANCZOS)
    debug["final_size"] = cropped.size

    # Crop zones depend on game - name is in different positions
    h = cropped.height
    debug["game_id"] = game_id

    if game_id == "mtg":
        # MTG: name at very top (3-12%), type line (55-62%), collector at bottom (92-98%)
        top_crop = cropped.crop((0, int(h * 0.02), cropped.width, int(h * 0.12)))
        mid_crop = cropped.crop((0, int(h * 0.53), cropped.width, int(h * 0.63)))
        bottom_crop = cropped.crop((0, int(h * 0.90), cropped.width, int(h * 0.99)))
    elif game_id == "riftbound":
        # Riftbound: name in middle (20-40%), collector at bottom (90-98%)
        top_crop = cropped.crop((0, int(h * 0.18), cropped.width, int(h * 0.42)))
        mid_crop = cropped.crop((0, int(h * 0.42), cropped.width, int(h * 0.60)))
        bottom_crop = cropped.crop((0, int(h * 0.88), cropped.width, int(h * 0.98)))
    elif game_id == "pokemon":
        # Pokemon: name at top (3-12%), HP area, collector at bottom
        top_crop = cropped.crop((0, int(h * 0.02), cropped.width, int(h * 0.12)))
        mid_crop = cropped.crop((0, int(h * 0.12), cropped.width, int(h * 0.25)))
        bottom_crop = cropped.crop((0, int(h * 0.90), cropped.width, int(h * 0.99)))
    else:
        # Generic: top + middle + bottom
        top_crop = cropped.crop((0, int(h * 0.03), cropped.width, int(h * 0.20)))
        mid_crop = cropped.crop((0, int(h * 0.15), cropped.width, int(h * 0.45)))
        bottom_crop = cropped.crop((0, int(h * 0.85), cropped.width, int(h * 0.98)))

    # Combine all zones for OCR
    from PIL import Image as PILImage
    total_h = top_crop.height + mid_crop.height + bottom_crop.height
    combined = PILImage.new("RGB", (cropped.width, total_h))
    combined.paste(top_crop, (0, 0))
    combined.paste(mid_crop, (0, top_crop.height))
    combined.paste(bottom_crop, (0, top_crop.height + mid_crop.height))
    debug["ocr_crop"] = f"top:{top_crop.size} + mid:{mid_crop.size} + bottom:{bottom_crop.size}"

    buf = BytesIO()
    combined.save(buf, format="JPEG", quality=85)
    return buf.getvalue(), debug


def extract_text_from_image(image_bytes: bytes) -> list[str]:
    """
    Simple text extraction using contrast analysis.
    Returns candidate text regions as lines.
    Since we don't have Tesseract server-side, we return the image
    for client-side OCR processing. This is a placeholder that
    could be enhanced with pytesseract if installed.
    """
    # For now, return empty - the frontend Tesseract.js handles OCR
    # This function exists for future server-side OCR integration
    return []
