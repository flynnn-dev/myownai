"""Desktop screenshot capture (primary monitor)."""
from __future__ import annotations

import base64
import io
from datetime import datetime, timezone

from PIL import Image, ImageGrab

from computer.windows import screen_size


def get_resolution() -> dict[str, int]:
    w, h = screen_size()
    return {"width": w, "height": h}


def grab() -> Image.Image:
    try:
        return ImageGrab.grab(all_screens=False)
    except OSError as exc:
        raise RuntimeError(f"Screen capture failed: {exc}. Is the desktop locked?") from exc


def capture(max_width: int | None = None, quality: int = 80) -> dict:
    """Capture the screen and return a base64 JPEG plus metadata."""
    img = grab().convert("RGB")
    width, height = img.size
    if max_width and width > max_width:
        ratio = max_width / width
        img = img.resize((max_width, max(1, int(height * ratio))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=max(30, min(quality, 95)), optimize=True)
    return {
        "image": base64.b64encode(buf.getvalue()).decode("ascii"),
        "mime": "image/jpeg",
        "width": width,
        "height": height,
        "image_width": img.size[0],
        "image_height": img.size[1],
        "bytes": buf.tell(),
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
    }
