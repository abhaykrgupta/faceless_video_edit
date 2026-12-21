"""Hook title overlay burned onto the first ~3 seconds of the video."""
import cv2
import numpy as np
from PIL import Image, ImageDraw

from core.captions_render import _get_font, font_name_for_lang

FADE_OUT_SEC = 0.4


def _hex_to_rgb(hex_color: str):
    hex_color = hex_color.lstrip("#")[:6]
    return tuple(int(hex_color[i:i + 2], 16) for i in (0, 2, 4))


def draw_hook_title(frame_bgr, title_text: str, t: float, title_style: dict, W: int, H: int,
                     duration: float = 3.0, lang: str = "en"):
    if not title_text or t >= duration:
        return frame_bgr

    font_name = font_name_for_lang(title_style.get("font", "Arial-Bold"), lang)
    color_rgb = _hex_to_rgb(title_style.get("color", "#FFFFFF"))
    bg_rgb = _hex_to_rgb(title_style.get("bg", "#000000"))
    font_size = round(H * 0.045)

    alpha = 1.0
    fade_start = duration - FADE_OUT_SEC
    if t > fade_start:
        alpha = max(0.0, 1 - (t - fade_start) / FADE_OUT_SEC)

    base = Image.fromarray(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)).convert("RGBA")
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    font = _get_font(font_name, font_size)
    max_width = W * 0.85

    words = title_text.split()
    lines, current = [], ""
    for w in words:
        test = (current + " " + w).strip()
        if draw.textlength(test, font=font) <= max_width:
            current = test
        else:
            if current:
                lines.append(current)
            current = w
    if current:
        lines.append(current)

    line_height = font_size * 1.25
    line_widths = [draw.textlength(line, font=font) for line in lines]
    box_width = max(line_widths) + 60
    block_height = line_height * len(lines)
    y0 = H * 0.08

    draw.rectangle(
        [
            (W / 2 - box_width / 2, y0 - 20),
            (W / 2 + box_width / 2, y0 + block_height + 20),
        ],
        fill=(*bg_rgb, int(180 * alpha)),
    )

    y = y0
    for line, w_line in zip(lines, line_widths):
        x = (W - w_line) / 2
        draw.text((x, y), line, font=font, fill=(*color_rgb, int(255 * alpha)))
        y += line_height

    composed = Image.alpha_composite(base, overlay).convert("RGB")
    return cv2.cvtColor(np.array(composed), cv2.COLOR_RGB2BGR)
