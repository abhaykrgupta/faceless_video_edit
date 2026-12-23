"""Load channel profile YAML files from profiles/<name>.yaml.

Every profile shares one schema (see PROFILES_PLAN.md) -- no profile name is ever
special-cased in code. A new YAML file here is automatically a new profile."""
import os
import yaml
from dataclasses import dataclass, field

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROFILES_DIR = os.path.join(REPO_ROOT, "profiles")

REQUIRED_TOP_KEYS = {
    "name", "languages", "pause_between_scenes", "max_shot_seconds",
    "captions", "music_dir", "sfx_dir", "drone_fallback", "title_style", "animation",
}
REQUIRED_LANGS = {"en", "hi"}
REQUIRED_MAX_SHOT_KEYS = {"short", "long"}
REQUIRED_CAPTION_KEYS = {
    "font", "words_per_chunk", "size_ratio", "color", "highlight_color",
    "outline_color", "outline_px",
}
REQUIRED_TITLE_KEYS = {"font", "color", "bg"}
REQUIRED_ANIMATION_KEYS = {
    "motion_mix", "push_in_pct", "punch_in", "ease", "shot_transition",
    "shot_crossfade_sec", "scene_transition", "scene_crossfade_sec",
    "first_scene_override", "last_scene_override", "flash",
    "flicker_allowed", "shake_allowed", "whoosh_every_n_scenes",
    "max_whoosh_per_minute", "extra_punch_on_numbers",
}

VALID_MOTIONS = {"push_in", "pan_left", "pan_right", "punch_in"}
VALID_TRANSITIONS = {"crossfade", "hard_cut"}
VALID_EASE = {"linear", "ease_out"}


@dataclass
class Profile:
    name: str
    languages: dict
    pause_between_scenes: float
    max_shot_seconds: dict
    captions: dict
    music_dir: str
    sfx_dir: str
    drone_fallback: bool
    title_style: dict
    animation: dict
    watermark: str | None = None
    disclaimer: str | None = None

    def voice_for(self, lang: str = "en"):
        if lang not in self.languages:
            raise ValueError(f"Profile '{self.name}' has no '{lang}' voice config")
        return self.languages[lang]["voice"], self.languages[lang]["speed"]

    def max_shot_for(self, video_seconds: float) -> float:
        """<=90s -> short, >=180s -> long, interpolated in between."""
        short = self.max_shot_seconds["short"]
        long_ = self.max_shot_seconds["long"]
        if video_seconds <= 90:
            return short
        if video_seconds >= 180:
            return long_
        t = (video_seconds - 90) / (180 - 90)
        return short + (long_ - short) * t


def list_profiles() -> list[str]:
    return sorted(
        f[:-5] for f in os.listdir(PROFILES_DIR) if f.endswith(".yaml")
    )


def _err(profile_name: str, msg: str):
    raise ValueError(f"Profile '{profile_name}': {msg}")


def _validate(name: str, data: dict):
    missing = REQUIRED_TOP_KEYS - data.keys()
    if missing:
        _err(name, f"missing required key(s): {sorted(missing)}")

    langs = data["languages"]
    missing_langs = REQUIRED_LANGS - langs.keys()
    if missing_langs:
        _err(name, f"languages missing required language(s): {sorted(missing_langs)}")
    for lang, cfg in langs.items():
        if "voice" not in cfg or "speed" not in cfg:
            _err(name, f"languages.{lang} must have 'voice' and 'speed'")

    max_shot = data["max_shot_seconds"]
    missing_ms = REQUIRED_MAX_SHOT_KEYS - max_shot.keys()
    if missing_ms:
        _err(name, f"max_shot_seconds missing key(s): {sorted(missing_ms)}")
    elif max_shot["short"] > max_shot["long"]:
        _err(name, "max_shot_seconds.short must be <= max_shot_seconds.long")

    captions = data["captions"]
    missing_cap = REQUIRED_CAPTION_KEYS - captions.keys()
    if missing_cap:
        _err(name, f"captions missing key(s): {sorted(missing_cap)}")
    elif captions["words_per_chunk"] < 1:
        _err(name, "captions.words_per_chunk must be >= 1")

    title = data["title_style"]
    missing_title = REQUIRED_TITLE_KEYS - title.keys()
    if missing_title:
        _err(name, f"title_style missing key(s): {sorted(missing_title)}")

    anim = data["animation"]
    missing_anim = REQUIRED_ANIMATION_KEYS - anim.keys()
    if missing_anim:
        _err(name, f"animation missing key(s): {sorted(missing_anim)}")
        return

    bad_motions = set(anim["motion_mix"]) - VALID_MOTIONS
    if bad_motions:
        _err(name, f"animation.motion_mix has unknown motion(s): {sorted(bad_motions)}")
    if anim["shot_transition"] not in VALID_TRANSITIONS:
        _err(name, f"animation.shot_transition must be one of {sorted(VALID_TRANSITIONS)}")
    if anim["scene_transition"] not in VALID_TRANSITIONS:
        _err(name, f"animation.scene_transition must be one of {sorted(VALID_TRANSITIONS)}")
    if anim["ease"] not in VALID_EASE:
        _err(name, f"animation.ease must be one of {sorted(VALID_EASE)}")
    if "punch_in" in anim["motion_mix"] and not anim["punch_in"]:
        _err(name, "animation.motion_mix includes 'punch_in' but animation.punch_in is null")
    if "push_in" in anim["motion_mix"] and anim["push_in_pct"] is None:
        _err(name, "animation.motion_mix includes 'push_in' but animation.push_in_pct is null")


def load_profile(name: str) -> Profile:
    path = os.path.join(PROFILES_DIR, f"{name}.yaml")
    if not os.path.isfile(path):
        available = ", ".join(list_profiles())
        raise FileNotFoundError(f"No profile '{name}' at {path}. Available: {available}")

    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)

    _validate(name, data)

    return Profile(
        name=data["name"],
        languages=data["languages"],
        pause_between_scenes=data["pause_between_scenes"],
        max_shot_seconds=data["max_shot_seconds"],
        captions=data["captions"],
        music_dir=os.path.join(REPO_ROOT, data["music_dir"]),
        sfx_dir=os.path.join(REPO_ROOT, data["sfx_dir"]),
        drone_fallback=data["drone_fallback"],
        title_style=data["title_style"],
        animation=data["animation"],
        watermark=data.get("watermark"),
        disclaimer=data.get("disclaimer"),
    )
