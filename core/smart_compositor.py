"""Shot-aware compositor for the Smart Profiles auto-animation path.
Scenes with a manual effect/motion tag ([shake],[pan-left],[pan-right],[flash],[flicker])
fall back to the legacy single-shot rendering for that scene only -- manual tags always
win over automatic animation (priority: manual tags > UI settings > profile config)."""
import math
import subprocess
import cv2
import numpy as np

from core.motion import FORMATS, FPS, zoomed as legacy_zoomed
from core.framing import frame_source, framing_sequence, compute_zoom_and_center, warp, FRAMING_ZOOM
from core.captions_render import find_active_chunk, draw_caption
from core.title import draw_hook_title
from core.effects import get_rng, apply_shake, apply_flicker, apply_flash

MANUAL_TAGS = {"shake", "pan-left", "pan-right", "flash", "flicker"}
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


def _has_manual_tag(effects):
    return any(e in MANUAL_TAGS for e in effects)


def _pick_motion(anim, is_last, prev_motion, rng):
    if is_last and anim.get("last_scene_override") in ("zoom_out_slow", "push_in_very_slow"):
        return anim["last_scene_override"]
    pool = anim["motion_mix"]
    choices = [m for m in pool if m != prev_motion] or pool
    return rng.choice(choices)


def _shot_list(scene):
    """[{start, end, label, framing_zoom}] in scene-relative seconds. Trailing pause
    is appended to the last shot (that's where the scene-crossfade happens)."""
    boundaries = scene["shot_boundaries"]
    voice_dur = scene["duration"]
    pause_after = scene.get("pause_after", 0.0)
    cuts = [0.0] + list(boundaries) + [voice_dur]
    n_shots = len(cuts) - 1
    labels = scene["_framing_labels"]
    shots = []
    for i in range(n_shots):
        start, end = cuts[i], cuts[i + 1]
        if i == n_shots - 1:
            end += pause_after
        shots.append({"start": start, "end": end, "label": labels[i], "framing_zoom": FRAMING_ZOOM[labels[i]]})
    return shots


def _first_frame_of_shot(img, W, H, motion, shot, anim):
    z, cx, cy = compute_zoom_and_center(W, H, motion, 0.0, shot["end"] - shot["start"],
                                         shot["framing_zoom"], anim, anim["ease"])
    return warp(img, W, H, z, cx, cy)


def _render_manual_scene(proc, img, scene, i, n, framed_images, rng, fps, W, H,
                          hook_title, hook_duration, lang, global_t_start, video_dur, profile):
    """Legacy single-shot rendering (alternating zoom + manual tag effects) for
    scenes that carry an explicit [tag] -- manual tags override automatic animation."""
    effects = scene["effects"]
    chunks = scene["chunks"]
    pan_dir = next((e for e in effects if e in PAN_TAGS), None)
    zoom_in = i % 2 == 0
    frames = max(1, round(video_dur * fps))
    global_t = global_t_start

    for f in range(frames):
        progress = f / max(frames - 1, 1)
        t = f / fps
        frame = legacy_zoomed(img, progress, zoom_in, W, H, pan_dir=pan_dir)

        if "shake" in effects:
            frame = apply_shake(frame, rng)
        if "flicker" in effects:
            frame = apply_flicker(frame, rng)

        chunk = find_active_chunk(chunks, t)
        frame = draw_caption(frame, chunk, t, profile.captions, W, H, lang=lang)

        if hook_title and global_t < hook_duration:
            frame = draw_hook_title(frame, hook_title, global_t, profile.title_style, W, H,
                                     duration=hook_duration, lang=lang)

        if "flash" in effects:
            frame = apply_flash(frame, t)

        proc.stdin.write(np.ascontiguousarray(frame, dtype=np.uint8).tobytes())
        global_t += 1.0 / fps


def render_smart_video(scenes_data, out_path, profile, fmt="reel", fps=FPS,
                        hook_title=None, hook_duration=3.0, seed_key="default", lang="en"):
    """scenes_data: [{image_path, duration, pause_after, chunks, effects,
    shot_boundaries, words}]. 'duration' is voice-only seconds; 'pause_after' is the
    profile's pause (0.0 for the last scene). Returns (out_path, whoosh_scene_indices)
    -- the set of scene indices after which a whoosh sfx should play, for render.py
    to overlay on the audio track at the matching timestamp."""
    W, H = FORMATS[fmt]
    anim = profile.animation
    n = len(scenes_data)
    rng = get_rng(seed_key)

    raw_images = [cv2.imread(s["image_path"]) for s in scenes_data]
    for path, img in zip((s["image_path"] for s in scenes_data), raw_images):
        if img is None:
            raise ValueError(f"Failed to read image: {path}")
    framed_images = [frame_source(img, W, H) for img in raw_images]

    for s in scenes_data:
        n_shots = len(s["shot_boundaries"]) + 1
        s["_framing_labels"] = framing_sequence(n_shots, rng)

    total_video_seconds = sum(s["duration"] + s.get("pause_after", 0.0) for s in scenes_data)
    whoosh_scene_indices = set()
    every = anim.get("whoosh_every_n_scenes")
    if every:
        whoosh_cap = None
        if total_video_seconds > 90 and anim.get("max_whoosh_per_minute"):
            whoosh_cap = math.ceil(anim["max_whoosh_per_minute"] * total_video_seconds / 60)
        count = 0
        for i in range(every - 1, n - 1, every):
            if whoosh_cap is not None and count >= whoosh_cap:
                break
            whoosh_scene_indices.add(i)
            count += 1

    proc = _ffmpeg_writer(out_path, W, H, fps)
    global_t = 0.0
    prev_motion = None

    for i, scene in enumerate(scenes_data):
        img = framed_images[i]
        effects = scene["effects"]
        is_first, is_last = i == 0, i == n - 1
        video_dur = scene["duration"] + scene.get("pause_after", 0.0)

        if _has_manual_tag(effects):
            _render_manual_scene(proc, img, scene, i, n, framed_images, rng, fps, W, H,
                                  hook_title, hook_duration, lang, global_t, video_dur, profile)
            global_t += video_dur
            prev_motion = None
            continue

        motion = _pick_motion(anim, is_last, prev_motion, rng)
        prev_motion = motion
        flicker_overlay = is_first and anim.get("first_scene_override") == "flicker"
        shots = _shot_list(scene)
        chunks = scene["chunks"]
        numbers_t = []
        if anim.get("extra_punch_on_numbers") and motion == "punch_in":
            numbers_t = [w["start"] for w in scene.get("words", []) if any(c.isdigit() for c in w["text"])]

        shot_fade = anim["shot_crossfade_sec"] if anim["shot_transition"] == "crossfade" else 0.0
        scene_fade = anim["scene_crossfade_sec"] if anim["scene_transition"] == "crossfade" else 0.0

        for si, shot in enumerate(shots):
            shot_dur = shot["end"] - shot["start"]
            frames = max(1, round(shot_dur * fps))
            is_last_shot = si == len(shots) - 1

            if is_last_shot:
                fade_sec = 0.0 if is_last else scene_fade
            else:
                fade_sec = shot_fade

            for f in range(frames):
                t = f / fps
                t_scene = shot["start"] + t

                z, cx, cy = compute_zoom_and_center(W, H, motion, t, shot_dur, shot["framing_zoom"], anim, anim["ease"])
                if numbers_t and any(abs(t_scene - nt) < 0.1 for nt in numbers_t):
                    z = min(z + 0.03, 1.3)
                frame = warp(img, W, H, z, cx, cy)

                if flicker_overlay:
                    frame = apply_flicker(frame, rng)

                if fade_sec and t >= shot_dur - fade_sec:
                    a = min(max((t - (shot_dur - fade_sec)) / fade_sec, 0.0), 1.0)
                    if is_last_shot and not is_last:
                        next_scene = scenes_data[i + 1]
                        next_motion = _pick_motion(anim, i + 1 == n - 1, motion, rng)
                        next_shots = _shot_list(next_scene)
                        nframe = _first_frame_of_shot(framed_images[i + 1], W, H, next_motion, next_shots[0], anim)
                    elif not is_last_shot:
                        nframe = _first_frame_of_shot(img, W, H, motion, shots[si + 1], anim)
                    else:
                        nframe = None
                    if nframe is not None:
                        frame = cv2.addWeighted(frame, 1 - a, nframe, a, 0)

                chunk = find_active_chunk(chunks, t_scene)
                frame = draw_caption(frame, chunk, t_scene, profile.captions, W, H, lang=lang)

                if hook_title and global_t < hook_duration:
                    frame = draw_hook_title(frame, hook_title, global_t, profile.title_style, W, H,
                                             duration=hook_duration, lang=lang)

                flash_cfg = anim.get("flash")
                if flash_cfg and ((is_first and "first" in flash_cfg["scenes"]) or
                                  (is_last and "last" in flash_cfg["scenes"])) and t_scene < flash_cfg["duration"]:
                    frame = apply_flash(frame, t_scene, duration=flash_cfg["duration"])

                proc.stdin.write(np.ascontiguousarray(frame, dtype=np.uint8).tobytes())
                global_t += 1.0 / fps

    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg exited with code {proc.returncode}")
    return out_path, whoosh_scene_indices
