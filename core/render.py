"""Orchestrates: parse script -> TTS -> whisper captions -> compositor -> mux audio -> final mp4."""
import os
import subprocess
import numpy as np
import soundfile as sf

from core.script_parser import parse_script
from core.profiles import load_profile
from core.images import load_images
from core.tts import synthesize_all
from core.captions import get_script_aligned_words, chunk_captions
from core.compositor import render_scenes_video
from core.smart_compositor import render_smart_video
from core.timing import plan_video
from core.audio_mix import build_background_track, mix_voice_and_music, load_or_synth_sfx, overlay_sfx
from core.cache import load_cached_words, save_words


def _concat_wavs(wav_paths, out_path, pause_seconds=0.0):
    """Concatenates scene wavs, inserting pause_seconds of silence between each pair."""
    chunks = []
    sr = None
    for idx, p in enumerate(wav_paths):
        data, this_sr = sf.read(p)
        if sr is None:
            sr = this_sr
        elif this_sr != sr:
            raise ValueError(f"Sample rate mismatch: {p} is {this_sr}, expected {sr}")
        if idx > 0 and pause_seconds > 0:
            chunks.append(np.zeros(round(pause_seconds * sr), dtype=data.dtype))
        chunks.append(data)
    audio = np.concatenate(chunks)
    sf.write(out_path, audio, sr)
    return out_path


def render_video(script_path, images_dir, profile_name, fmt="reel", lang="en",
                  hook_title=None, out_path=None, job_dir=None,
                  voice_override=None, speed_override=None, progress_cb=None,
                  captions=True, auto_animation=True, pace="fast"):
    """progress_cb(stage: str, detail: str, percent: int), called at major pipeline stages."""
    def progress(stage, detail, percent):
        if progress_cb:
            progress_cb(stage, detail, percent)

    profile = load_profile(profile_name)
    scenes = parse_script(script_path)
    image_paths = load_images(images_dir)

    if len(image_paths) != len(scenes):
        raise ValueError(
            f"Scene/image count mismatch: {len(scenes)} scenes in script, "
            f"{len(image_paths)} images in {images_dir}"
        )

    job_dir = job_dir or os.path.dirname(os.path.abspath(script_path))
    audio_dir = os.path.join(job_dir, "audio")
    out_path = out_path or os.path.join(job_dir, "out", "final.mp4")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)

    progress("parsing", f"Parsed {len(scenes)} scenes", 5)

    tts_results = synthesize_all(scenes, profile, lang, audio_dir,
                                  voice_override=voice_override, speed_override=speed_override,
                                  progress_cb=progress)

    scenes_data = []
    n = len(tts_results)
    pause = profile.pause_between_scenes
    for i, (image_path, r) in enumerate(zip(image_paths, tts_results)):
        words = []
        if captions or auto_animation:
            cached_words = load_cached_words(r["cache_dir"])
            if cached_words is not None:
                words = cached_words
            else:
                words = get_script_aligned_words(r["wav_path"], r["scene"].text, language=lang)
                save_words(r["cache_dir"], words)
        chunks = chunk_captions(words, profile.captions["words_per_chunk"]) if captions else []
        is_last = i == n - 1
        pause_after = 0.0 if is_last else pause
        scenes_data.append({
            "image_path": image_path,
            "duration": r["duration"],  # voice-only seconds
            "pause_after": pause_after,
            "chunks": chunks,
            "effects": r["scene"].effects,
            "words": words,
        })
        if captions:
            progress("captions", f"Captions {i + 1}/{n}", 40 + round(20 * (i + 1) / n))
    if not captions:
        progress("captions", "Captions disabled, skipped", 60)

    progress("video", "Rendering video frames...", 65)
    silent_video = os.path.join(job_dir, "out", "_silent.mp4")
    whoosh_scene_indices = set()
    if auto_animation:
        plan = plan_video([{"duration": s["duration"], "words": s["words"]} for s in scenes_data], profile, pace=pace)
        for s, planned in zip(scenes_data, plan["scenes"]):
            s["shot_boundaries"] = planned["shot_boundaries"]
        for warning in plan["warnings"]:
            progress("warning", warning, 65)
        _, whoosh_scene_indices = render_smart_video(
            scenes_data, silent_video, profile, fmt=fmt, hook_title=hook_title,
            seed_key=os.path.abspath(script_path), lang=lang,
        )
    else:
        legacy_scenes = [
            {"image_path": s["image_path"], "duration": s["duration"] + s["pause_after"],
             "chunks": s["chunks"], "effects": s["effects"]}
            for s in scenes_data
        ]
        render_scenes_video(legacy_scenes, silent_video, profile, fmt=fmt, hook_title=hook_title,
                             seed_key=os.path.abspath(script_path), lang=lang)
    progress("video", "Video frames rendered", 85)

    voice_track = os.path.join(audio_dir, "_voice_track.wav")
    _concat_wavs([r["wav_path"] for r in tts_results], voice_track, pause_seconds=pause)

    progress("audio", "Mixing background audio...", 88)
    voice_data, sr = sf.read(voice_track)
    music = build_background_track(profile, len(voice_data) / sr, sr)
    mixed = mix_voice_and_music(voice_data, music)

    scene_start = 0.0
    for i, r in enumerate(tts_results):
        for sfx_name in r["scene"].sfx:
            sfx = load_or_synth_sfx(profile, sfx_name, sr)
            mixed = overlay_sfx(mixed, sfx, round(scene_start * sr))
        if i in whoosh_scene_indices:
            whoosh = load_or_synth_sfx(profile, "whoosh", sr)
            mixed = overlay_sfx(mixed, whoosh, round((scene_start + r["duration"]) * sr))
        scene_start += r["duration"]
        if i < n - 1:
            scene_start += pause

    mixed_track = os.path.join(audio_dir, "_mixed_track.wav")
    sf.write(mixed_track, mixed, sr)
    progress("audio", "Audio mixed", 93)

    progress("mux", "Muxing final video...", 96)
    mux_cmd = [
        "ffmpeg", "-y",
        "-i", silent_video,
        "-i", mixed_track,
        "-c:v", "copy", "-c:a", "aac", "-shortest",
        out_path,
    ]
    subprocess.run(mux_cmd, check=True, capture_output=True)

    progress("done", "Done", 100)
    return out_path
