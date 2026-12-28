"""Screenshot capture, AI-friendly resizing, coordinate mapping, and change detection."""
from __future__ import annotations

import base64
import io
from datetime import datetime, timezone

from PIL import Image, ImageChops

from computer import mouse, screenshot
from config import config


def resize_for_ai(img: Image.Image, max_width: int | None = None, quality: int = 72) -> dict:
    """Resize a PIL image to AI-friendly dimensions while retaining exact scale factors."""
    rgb = img.convert("RGB")
    orig_w, orig_h = rgb.size
    target_w = max_width or config.vision_max_width
    if target_w and orig_w > target_w:
        ratio = target_w / orig_w
        new_size = (target_w, max(1, int(round(orig_h * ratio))))
        resized = rgb.resize(new_size, Image.Resampling.LANCZOS)
    else:
        resized = rgb
    img_w, img_h = resized.size
    buf = io.BytesIO()
    resized.save(buf, format="JPEG", quality=max(30, min(quality, 95)), optimize=True)
    return {
        "image": base64.b64encode(buf.getvalue()).decode("ascii"),
        "mime": "image/jpeg",
        "width": orig_w,
        "height": orig_h,
        "image_width": img_w,
        "image_height": img_h,
        "scale_x": orig_w / max(1, img_w),
        "scale_y": orig_h / max(1, img_h),
        "bytes": buf.tell(),
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
    }


def capture_for_ai(max_width: int | None = None, quality: int = 72) -> dict:
    img = screenshot.grab()
    return resize_for_ai(img, max_width=max_width, quality=quality)


def map_to_screen(
    x: float,
    y: float,
    *,
    width: int,
    height: int,
    image_width: int,
    image_height: int,
) -> tuple[int, int]:
    """Convert resized-image coordinates to validated physical screen coordinates."""
    if image_width <= 0 or image_height <= 0 or width <= 0 or height <= 0:
        raise ValueError("Invalid image or screen dimensions for coordinate mapping.")
    sx = float(x) * (width / image_width)
    sy = float(y) * (height / image_height)
    return mouse.validate_point(sx, sy)


def image_diff_ratio(prev_b64: str | None, curr_b64: str | None) -> float | None:
    """Fast normalized pixel difference [0.0, 1.0] between two base64 screenshots."""
    if not prev_b64 or not curr_b64:
        return None
    try:
        a = Image.open(io.BytesIO(base64.b64decode(prev_b64))).convert("L").resize((64, 36))
        b = Image.open(io.BytesIO(base64.b64decode(curr_b64))).convert("L").resize((64, 36))
        diff = ImageChops.difference(a, b)
        vals = list(diff.getdata())
        return round(sum(vals) / (len(vals) * 255.0), 4)
    except Exception:
        return None
