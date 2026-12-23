"""Kokoro-onnx wrapper: Scene -> wav file + exact duration, honoring per-scene
[voice:] and [emotion:] tag overrides. Caches by (scene text, voice, speed, lang)
so identical scenes across runs skip TTS entirely."""
import os
import shutil
import soundfile as sf

from core.profiles import Profile, REPO_ROOT
from core.script_parser import Scene
from core.cache import scene_cache_dir, cached_wav_path

MODEL_PATH = os.path.join(REPO_ROOT, "models", "kokoro-v1.0.int8.onnx")
VOICES_PATH = os.path.join(REPO_ROOT, "models", "voices-v1.0.bin")

LANG_CODE = {"en": "en-us", "hi": "hi"}

# Crude emotion -> speed multiplier. Kokoro has no native emotion conditioning;
# this is a cheap proxy, not real emotional TTS.
EMOTION_SPEED = {
    "sad": 0.9,
    "excited": 1.15,
    "angry": 1.1,
    "calm": 0.92,
    "scared": 1.05,
}

_kokoro = None


def get_kokoro():
    global _kokoro
    if _kokoro is None:
        from kokoro_onnx import Kokoro
        _kokoro = Kokoro(MODEL_PATH, VOICES_PATH)
    return _kokoro


def synthesize_scene(scene: Scene, profile: Profile, lang: str, out_dir: str,
                      voice_override: str | None = None, speed_override: float | None = None) -> tuple[str, float, str]:
    """Generate wav for one scene. Returns (wav_path, duration_seconds, cache_dir)."""
    base_voice, base_speed = profile.voice_for(lang)
    base_voice = voice_override or base_voice
    base_speed = speed_override if speed_override is not None else base_speed

    voice = scene.voice or base_voice
    speed = base_speed * EMOTION_SPEED.get(scene.emotion, 1.0)

    cache_dir = scene_cache_dir(scene.text, voice, speed, lang)
    cache_wav = cached_wav_path(cache_dir)

    os.makedirs(out_dir, exist_ok=True)
    wav_path = os.path.join(out_dir, f"scene_{scene.index:03d}.wav")

    if os.path.isfile(cache_wav):
        shutil.copyfile(cache_wav, wav_path)
        samples, sr = sf.read(wav_path)
    else:
        kokoro = get_kokoro()
        samples, sr = kokoro.create(scene.text, voice=voice, speed=speed, lang=LANG_CODE[lang])
        sf.write(wav_path, samples, sr)
        sf.write(cache_wav, samples, sr)

    duration = len(samples) / sr
    return wav_path, duration, cache_dir


def synthesize_all(scenes: list[Scene], profile: Profile, lang: str, out_dir: str,
                    voice_override: str | None = None, speed_override: float | None = None,
                    progress_cb=None) -> list[dict]:
    """Returns list of {scene, wav_path, duration, cache_dir} in scene order."""
    results = []
    n = len(scenes)
    for i, scene in enumerate(scenes):
        wav_path, duration, cache_dir = synthesize_scene(scene, profile, lang, out_dir, voice_override, speed_override)
        results.append({"scene": scene, "wav_path": wav_path, "duration": duration, "cache_dir": cache_dir})
        if progress_cb:
            progress_cb("voice", f"Voice {i + 1}/{n}", 10 + round(30 * (i + 1) / n))
    return results
