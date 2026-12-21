"""Effect-tag handlers (shake, pan, flash, flicker) + a per-video RNG for variety."""
import hashlib
import random
import numpy as np
import cv2


def get_rng(seed_key: str) -> random.Random:
    """Deterministic per-script RNG: same script -> same look, different scripts -> vary."""
    h = hashlib.sha256(seed_key.encode()).hexdigest()
    return random.Random(int(h[:16], 16))


def pan_center(W: int, H: int, z: float, direction: str, progress: float):
    """Center point to feed getRotationMatrix2D for a pan-left/pan-right sweep."""
    max_shift_x = (z - 1) * W / 2 * 0.9
    sign = -1 if direction == "pan-left" else 1
    offset = sign * max_shift_x * (progress * 2 - 1)
    return W / 2 + offset, H / 2


def apply_shake(frame, rng: random.Random, magnitude: int = 8):
    dx = rng.uniform(-magnitude, magnitude)
    dy = rng.uniform(-magnitude, magnitude)
    H, W = frame.shape[:2]
    m = np.float32([[1, 0, dx], [0, 1, dy]])
    return cv2.warpAffine(frame, m, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def apply_flicker(frame, rng: random.Random, low: float = 0.85, high: float = 1.05):
    factor = rng.uniform(low, high)
    out = frame.astype(np.float32) * factor
    return np.clip(out, 0, 255).astype(np.uint8)


def apply_flash(frame, t_local: float, duration: float = 0.15, color=(255, 255, 255)):
    if t_local >= duration:
        return frame
    alpha = 1.0 - (t_local / duration)
    overlay = np.full_like(frame, color, dtype=np.uint8)
    return cv2.addWeighted(frame, 1 - alpha, overlay, alpha, 0)
