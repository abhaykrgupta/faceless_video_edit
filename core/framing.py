"""Shot framing (A/B/C baseline zoom levels) + per-shot motion math for the
smart-profiles auto-animation path. The legacy core/motion.py + core/compositor.py
path is untouched and still used verbatim when auto-animation is off."""
import random
import cv2
import numpy as np

from core.effects import pan_center

FRAMING_ZOOM = {"A": 1.0, "B": 1.2, "C": 1.1}
MAX_TOTAL_ZOOM = 1.3
ANCHOR_Y = 0.55  # crop anchor: centre x, 55% down
BLUR_TOLERANCE = 0.2  # if cover-crop would remove more than this fraction, blur-fit instead


def cover_resize_anchored(img, W, H, anchor_y=ANCHOR_Y):
    """Like images.cover_resize, but crops with a vertical anchor (default 55% down)
    instead of dead center."""
    h, w = img.shape[:2]
    s = max(W / w, H / h)
    img = cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA)
    x = (img.shape[1] - W) // 2
    y = round((img.shape[0] - H) * anchor_y)
    y = max(0, min(y, img.shape[0] - H))
    return img[y:y + H, x:x + W]


def needs_blur_fit(img, W, H, tolerance=BLUR_TOLERANCE):
    """True if a straight cover-crop would remove more than `tolerance` of the
    image's shorter dimension -- i.e. its aspect ratio is too different from the
    target format to crop cleanly."""
    h, w = img.shape[:2]
    img_ratio = w / h
    target_ratio = W / H
    if img_ratio > target_ratio:
        cropped_frac = 1 - (target_ratio / img_ratio)
    else:
        cropped_frac = 1 - (img_ratio / target_ratio)
    return cropped_frac > tolerance


def fit_with_blur_background(img, W, H):
    """Fills the frame with a blurred, cover-cropped copy of the image, then
    overlays the image fitted (contain, no crop) on top, centered."""
    bg = cover_resize_anchored(img, W, H)
    bg = cv2.GaussianBlur(bg, (0, 0), sigmaX=25)

    h, w = img.shape[:2]
    scale = min(W / w, H / h)
    new_w, new_h = max(1, round(w * scale)), max(1, round(h * scale))
    fg = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_AREA)

    x0 = (W - new_w) // 2
    y0 = (H - new_h) // 2
    out = bg.copy()
    out[y0:y0 + new_h, x0:x0 + new_w] = fg
    return out


def frame_source(img, W, H):
    """Picks anchored cover-crop or blurred-background fit depending on aspect match."""
    if needs_blur_fit(img, W, H):
        return fit_with_blur_background(img, W, H)
    return cover_resize_anchored(img, W, H)


def framing_sequence(n_shots: int, rng: random.Random) -> list[str]:
    """First shot is always 'A' (full 1.0x). Remaining shots are 'B'/'C' in a
    seed-varied order, never repeating the previous letter back-to-back."""
    if n_shots <= 0:
        return []
    if n_shots == 1:
        return ["A"]
    labels = ["A"]
    pool = ["B", "C"]
    prev = "A"
    for _ in range(n_shots - 1):
        choices = [c for c in pool if c != prev] or pool
        choice = rng.choice(choices)
        labels.append(choice)
        prev = choice
    return labels


def compute_zoom_and_center(W, H, motion, t, shot_duration, framing_zoom, anim_cfg, ease):
    """Returns (z, cx, cy) for cv2.getRotationMatrix2D, given elapsed time t (seconds)
    within the current shot."""
    progress = min(1.0, t / shot_duration) if shot_duration > 0 else 1.0
    eased = 1 - (1 - progress) ** 2 if ease == "ease_out" else progress

    if motion == "punch_in":
        cfg = anim_cfg.get("punch_in") or {"from": 1.0, "to": 1.2, "duration": 0.25, "drift": False}
        dur = cfg["duration"]
        if t <= dur:
            pp = (t / dur) if dur > 0 else 1.0
            z = cfg["from"] + (cfg["to"] - cfg["from"]) * pp
        else:
            z = cfg["to"]
            if cfg.get("drift"):
                remaining = shot_duration - dur
                drift_progress = (t - dur) / remaining if remaining > 0 else 0.0
                z += 0.02 * drift_progress
        return min(z, MAX_TOTAL_ZOOM), W / 2, H / 2

    if motion == "zoom_out_slow":
        pct = anim_cfg.get("push_in_pct") or 0.06
        z = max(1.0, (framing_zoom + pct) - pct * eased)
        return min(z, MAX_TOTAL_ZOOM), W / 2, H / 2

    if motion == "push_in_very_slow":
        pct = (anim_cfg.get("push_in_pct") or 0.06) * 0.5
        z = min(framing_zoom + pct * eased, MAX_TOTAL_ZOOM)
        return z, W / 2, H / 2

    if motion in ("pan_left", "pan_right"):
        z = min(framing_zoom + 0.05, MAX_TOTAL_ZOOM)
        direction = motion.replace("_", "-")
        cx, cy = pan_center(W, H, z, direction, eased)
        return z, cx, cy

    # default: push_in
    pct = anim_cfg.get("push_in_pct") or 0.0
    z = min(framing_zoom + pct * eased, MAX_TOTAL_ZOOM)
    return z, W / 2, H / 2


def warp(img, W, H, z, cx, cy):
    m = cv2.getRotationMatrix2D((cx, cy), 0, z)
    return cv2.warpAffine(img, m, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
