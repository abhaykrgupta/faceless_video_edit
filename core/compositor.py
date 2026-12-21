"""Composite per-scene frames (motion + captions + hook title) and pipe to ffmpeg."""
import subprocess
import cv2
import numpy as np

from core.images import load_and_resize
from core.motion import FORMATS, ZOOM, FADE, FPS, zoomed
from core.captions_render import find_active_chunk, draw_caption
from core.title import draw_hook_title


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
                         hook_title=None, hook_duration=3.0):
    """scenes_data: [{image_path, duration, chunks}] in scene order.
    Writes a silent (video-only) mp4 with motion + captions + hook title burned in."""
    W, H = FORMATS[fmt]
    images = [load_and_resize(s["image_path"], W, H) for s in scenes_data]
    n = len(images)
    proc = _ffmpeg_writer(out_path, W, H, fps)

    global_t = 0.0
    for i, (img, sdata) in enumerate(zip(images, scenes_data)):
        dur = sdata["duration"]
        chunks = sdata["chunks"]
        zoom_in = (i % 2 == 0)
        frames = max(1, round(dur * fps))
        is_last = i == n - 1
        fade_frames = 0 if is_last else min(round(FADE * fps), frames - 1)
        next_img = None if is_last else images[i + 1]
        next_zoom_in = None if is_last else ((i + 1) % 2 == 0)

        for f in range(frames):
            progress = f / max(frames - 1, 1)
            t_local = f / fps
            frame = zoomed(img, progress, zoom_in, W, H)

            if fade_frames and f >= frames - fade_frames:
                a = (f - (frames - fade_frames)) / fade_frames
                a = min(max(a, 0.0), 1.0)
                next_frame0 = zoomed(next_img, 0.0, next_zoom_in, W, H)
                frame = cv2.addWeighted(frame, 1 - a, next_frame0, a, 0)

            chunk = find_active_chunk(chunks, t_local)
            frame = draw_caption(frame, chunk, t_local, profile.captions, W, H)

            if hook_title and global_t < hook_duration:
                frame = draw_hook_title(frame, hook_title, global_t, profile.title_style, W, H, duration=hook_duration)

            proc.stdin.write(np.ascontiguousarray(frame, dtype=np.uint8).tobytes())
            global_t += 1.0 / fps

    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg exited with code {proc.returncode}")
    return out_path
