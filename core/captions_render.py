"""Burn 3-word caption chunks onto a frame: active word highlighted, outlined, auto-shrink."""
import os
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from core.profiles import REPO_ROOT

FONTS_DIR = os.path.join(REPO_ROOT, "assets", "fonts")
FALLBACK_FONT = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"

_font_cache = {}


def _resolve_font_path(name: str) -> str:
    candidate = os.path.join(FONTS_DIR, f"{name}.ttf")
    return candidate if os.path.isfile(candidate) else FALLBACK_FONT


def _get_font(name: str, size: int):
    key = (name, size)
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(_resolve_font_path(name), size)
    return _font_cache[key]


def find_active_chunk(chunks: list[dict], t: float):
    if not chunks:
        return None
    if t < chunks[0]["start"]:
        return chunks[0]
    for i, c in enumerate(chunks):
        if c["start"] <= t <= c["end"]:
            return c
        if i + 1 < len(chunks) and c["end"] < t < chunks[i + 1]["start"]:
            return c
    return chunks[-1]


def _active_word_index(chunk: dict, t: float) -> int:
    words = chunk["words"]
    for i, w in enumerate(words):
        if w["start"] <= t <= w["end"]:
            return i
        if i + 1 < len(words) and w["end"] < t < words[i + 1]["start"]:
            return i + 1
    if t < words[0]["start"]:
        return 0
    return len(words) - 1


def _draw_outlined_text(draw, pos, text, font, fill, outline_color, outline_px):
    x, y = pos
    for dx in range(-outline_px, outline_px + 1):
        for dy in range(-outline_px, outline_px + 1):
            if dx == 0 and dy == 0:
                continue
            draw.text((x + dx, y + dy), text, font=font, fill=outline_color)
    draw.text((x, y), text, font=font, fill=fill)


def draw_caption(frame_bgr, chunk: dict | None, t: float, caption_style: dict, W: int, H: int):
    if chunk is None:
        return frame_bgr

    words = chunk["words"]
    active_idx = _active_word_index(chunk, t)

    font_name = caption_style.get("font", "Arial-Bold")
    font_size = max(10, round(caption_style.get("size_ratio", 0.055) * H))
    outline_px = caption_style.get("outline_px", 3)
    color = caption_style.get("color", "#FFFFFF")
    highlight = caption_style.get("highlight_color", "#FFD700")
    outline_color = caption_style.get("outline_color", "#000000")

    img = Image.fromarray(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(img)

    max_width = W * 0.9
    while font_size > 10:
        font = _get_font(font_name, font_size)
        spacer = draw.textlength(" ", font=font)
        widths = [draw.textlength(w["text"], font=font) for w in words]
        if sum(widths) + spacer * (len(words) - 1) <= max_width:
            break
        font_size -= 2
    font = _get_font(font_name, font_size)
    spacer = draw.textlength(" ", font=font)
    widths = [draw.textlength(w["text"], font=font) for w in words]
    total_width = sum(widths) + spacer * (len(words) - 1)

    x = (W - total_width) / 2
    y = H * 0.78

    for i, w in enumerate(words):
        fill = highlight if i == active_idx else color
        _draw_outlined_text(draw, (x, y), w["text"], font, fill, outline_color, outline_px)
        x += widths[i] + spacer

    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
