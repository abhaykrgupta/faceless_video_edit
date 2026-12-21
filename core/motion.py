"""Alternating zoom-in/zoom-out + crossfade motion, piped as raw bgr24 frames to ffmpeg."""
import subprocess
import numpy as np
import cv2

from core.images import load_and_resize
from core.effects import pan_center

FORMATS = {
    "reel": (1080, 1920),
    "long": (1920, 1080),
}

ZOOM, FADE = 0.12, 0.35
FPS = 30


def zoomed(img, progress, zoom_in, W, H, pan_dir=None):
    if pan_dir:
        z = 1 + ZOOM  # constant comfortable zoom, gives headroom to pan across
        cx, cy = pan_center(W, H, z, pan_dir, progress)
    else:
        z = 1 + ZOOM * (progress if zoom_in else 1 - progress)  # never below 1.0x
        cx, cy = W / 2, H / 2
    m = cv2.getRotationMatrix2D((cx, cy), 0, z)
    return cv2.warpAffine(img, m, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def _ffmpeg_writer(out_path, W, H, fps):
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(fps),
        "-i", "-",
        "-an", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
        out_path,
    ]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def render_silent_video(image_paths, durations, out_path, fmt="reel", fps=FPS):
    """One image per scene, duration-matched. No audio. Used to validate motion only."""
    if len(image_paths) != len(durations):
        raise ValueError("image_paths and durations must be the same length")
    W, H = FORMATS[fmt]

    images = [load_and_resize(p, W, H) for p in image_paths]
    n = len(images)
    proc = _ffmpeg_writer(out_path, W, H, fps)

    for i, (img, dur) in enumerate(zip(images, durations)):
        zoom_in = (i % 2 == 0)
        frames = max(1, round(dur * fps))
        is_last = i == n - 1
        fade_frames = 0 if is_last else min(round(FADE * fps), frames - 1)
        next_img = None if is_last else images[i + 1]
        next_zoom_in = None if is_last else ((i + 1) % 2 == 0)

        for f in range(frames):
            progress = f / max(frames - 1, 1)
            frame = zoomed(img, progress, zoom_in, W, H)

            if fade_frames and f >= frames - fade_frames:
                a = (f - (frames - fade_frames)) / fade_frames
                a = min(max(a, 0.0), 1.0)
                next_frame0 = zoomed(next_img, 0.0, next_zoom_in, W, H)
                frame = cv2.addWeighted(frame, 1 - a, next_frame0, a, 0)

            proc.stdin.write(np.ascontiguousarray(frame, dtype=np.uint8).tobytes())

    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg exited with code {proc.returncode}")
    return out_path
