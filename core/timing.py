"""Timing engine: measures real narration length, then plans shots per scene.
Never assumes video length up front -- always works from measured TTS durations.
Pure planning logic; does not touch rendering (that's compositor.py, step 4)."""
import math

PACE_MULTIPLIERS = {"fast": 1.0, "normal": 1.3, "slow": 1.7}
MIN_SHOT_SECONDS = 1.2
MAX_SHOTS_PER_IMAGE = 3
SHORT_WINDOW_SECONDS = 15.0


def max_shot_for_scene(profile, scene_start: float, total_video_seconds: float, pace: str = "fast") -> float:
    """The first 15s of the video always uses the profile's 'short' value, regardless
    of total length. After that, uses the length-interpolated value. Image pace then
    multiplies the result."""
    if pace not in PACE_MULTIPLIERS:
        raise ValueError(f"Unknown image pace '{pace}', expected one of {sorted(PACE_MULTIPLIERS)}")
    if scene_start < SHORT_WINDOW_SECONDS:
        base = profile.max_shot_seconds["short"]
    else:
        base = profile.max_shot_for(total_video_seconds)
    return base * PACE_MULTIPLIERS[pace]


def plan_shots_for_scene(scene_duration: float, words: list[dict], max_shot: float):
    """Splits one scene's narration into shot boundaries (seconds, scene-relative),
    cut on the nearest word boundary. Returns (boundaries, warning_message_or_None).
    `boundaries` is a sorted list of cut points strictly between 0 and scene_duration
    (so len(boundaries) + 1 shots, capped at MAX_SHOTS_PER_IMAGE, never under
    MIN_SHOT_SECONDS each)."""
    if scene_duration <= 0:
        return [], None

    raw_shots = max(1, math.ceil(scene_duration / max_shot)) if max_shot > 0 else 1
    shots = min(raw_shots, MAX_SHOTS_PER_IMAGE)
    needs_warning = raw_shots > MAX_SHOTS_PER_IMAGE

    while shots > 1 and scene_duration / shots < MIN_SHOT_SECONDS:
        shots -= 1

    if shots <= 1:
        return [], needs_warning

    word_ends = [w["end"] for w in words] if words else []
    boundaries = []
    for k in range(1, shots):
        ideal = scene_duration * k / shots
        snapped = min(word_ends, key=lambda t: abs(t - ideal)) if word_ends else ideal
        boundaries.append(snapped)

    boundaries = sorted({b for b in boundaries if 0 < b < scene_duration})
    return boundaries, needs_warning


def plan_video(scenes: list[dict], profile, pace: str = "fast") -> dict:
    """scenes: [{duration: float, words: list[dict]}] -- duration is voice-only
    seconds per scene, words is the scene-relative whisper-aligned word list (used
    only to snap shot boundaries to word edges).

    Returns {scenes: [{...input..., scene_start, max_shot, shot_boundaries}],
             warnings: [str], total_video_seconds: float}."""
    n = len(scenes)
    pause = profile.pause_between_scenes
    total_video_seconds = sum(s["duration"] for s in scenes) + max(0, n - 1) * pause

    warnings = []
    scene_start = 0.0
    out = []
    for i, s in enumerate(scenes):
        max_shot = max_shot_for_scene(profile, scene_start, total_video_seconds, pace)
        boundaries, needs_warning = plan_shots_for_scene(s["duration"], s.get("words", []), max_shot)
        if needs_warning:
            warnings.append(
                f"Scene {i + 1} is {round(s['duration'])}s with one image. Split it or add images."
            )
        out.append({**s, "scene_start": scene_start, "max_shot": max_shot, "shot_boundaries": boundaries})
        scene_start += s["duration"]
        if i < n - 1:
            scene_start += pause

    return {"scenes": out, "warnings": warnings, "total_video_seconds": total_video_seconds}
