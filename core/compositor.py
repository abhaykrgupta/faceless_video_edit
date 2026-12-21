"""Composite per-scene frames (motion + captions + hook title) and pipe to ffmpeg."""
import subprocess
import cv2
import numpy as np

from core.images import load_and_resize
from core.motion import FORMATS, ZOOM, FADE, FPS, zoomed
from core.captions_render import find_active_chunk, draw_caption
from core.title import draw_hook_title
from core.effects import get_rng, apply_shake, apply_flicker, apply_flash

PAN_TAGS = {"pan-left", "pan-right"}


def _ffmpeg_writer(out_path, W, H, fps):
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(fps),
        "-i", "-",
        "-an", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
        out_path,
    ]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def render_scenes_video(scenes_data, out_path, profile, fmt="reel", fps=FPS,
                         hook_title=None, hook_duration=3.0, seed_key="default", lang="en"):
    """scenes_data: [{image_path, duration, chunks, effects}] in scene order.
    Writes a silent (video-only) mp4 with motion + effect tags + captions + hook title burned in."""
    W, H = FORMATS[fmt]
    images = [load_and_resize(s["image_path"], W, H) for s in scenes_data]
    n = len(images)
    proc = _ffmpeg_writer(out_path, W, H, fps)
    rng = get_rng(seed_key)
    start_zoom_in = rng.choice([True, False])  # randomizes the look across different scripts

    def zoom_in_for(idx):
        parity = idx % 2 == 0
        return start_zoom_in if parity else not start_zoom_in

    def pan_dir_for(idx):
        effects = scenes_data[idx]["effects"]
        for tag in effects:
            if tag in PAN_TAGS:
                return tag
        return None

    global_t = 0.0
    for i, (img, sdata) in enumerate(zip(images, scenes_data)):
        dur = sdata["duration"]
        chunks = sdata["chunks"]
        effects = sdata["effects"]
        pan_dir = pan_dir_for(i)
        frames = max(1, round(dur * fps))
        is_last = i == n - 1
        fade_frames = 0 if is_last else min(round(FADE * fps), frames - 1)
        next_img = None if is_last else images[i + 1]
        next_pan_dir = None if is_last else pan_dir_for(i + 1)
        next_zoom_in = None if is_last else zoom_in_for(i + 1)

        for f in range(frames):
            progress = f / max(frames - 1, 1)
            t_local = f / fps
            frame = zoomed(img, progress, zoom_in_for(i), W, H, pan_dir=pan_dir)

            if fade_frames and f >= frames - fade_frames:
                a = (f - (frames - fade_frames)) / fade_frames
                a = min(max(a, 0.0), 1.0)
                next_frame0 = zoomed(next_img, 0.0, next_zoom_in, W, H, pan_dir=next_pan_dir)
                frame = cv2.addWeighted(frame, 1 - a, next_frame0, a, 0)

            if "shake" in effects:
                frame = apply_shake(frame, rng)
            if "flicker" in effects:
                frame = apply_flicker(frame, rng)

            chunk = find_active_chunk(chunks, t_local)
            frame = draw_caption(frame, chunk, t_local, profile.captions, W, H, lang=lang)

            if hook_title and global_t < hook_duration:
                frame = draw_hook_title(frame, hook_title, global_t, profile.title_style, W, H,
                                         duration=hook_duration, lang=lang)

            if "flash" in effects:
                frame = apply_flash(frame, t_local)

            proc.stdin.write(np.ascontiguousarray(frame, dtype=np.uint8).tobytes())
            global_t += 1.0 / fps

    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg exited with code {proc.returncode}")
    return out_path
