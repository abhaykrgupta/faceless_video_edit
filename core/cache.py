"""Per-scene TTS + caption-timing cache, keyed by (scene text, voice, speed, lang).
Lets a repeated or resumed render skip regenerating identical scenes (and skip
re-running Whisper on audio that's already been aligned)."""
import os
import json
import hashlib

from core.profiles import REPO_ROOT

CACHE_ROOT = os.path.join(REPO_ROOT, ".cache", "scenes")


def scene_cache_dir(text: str, voice: str, speed: float, lang: str) -> str:
    key = f"{lang}|{voice}|{speed}|{text}"
    h = hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]
    d = os.path.join(CACHE_ROOT, h)
    os.makedirs(d, exist_ok=True)
    return d


def cached_wav_path(cache_dir: str) -> str:
    return os.path.join(cache_dir, "voice.wav")


def cached_words_path(cache_dir: str) -> str:
    return os.path.join(cache_dir, "words.json")


def load_cached_words(cache_dir: str):
    path = cached_words_path(cache_dir)
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_words(cache_dir: str, words: list[dict]):
    with open(cached_words_path(cache_dir), "w", encoding="utf-8") as f:
        json.dump(words, f)
