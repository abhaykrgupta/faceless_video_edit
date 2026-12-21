"""Load channel profile YAML files from profiles/<name>.yaml."""
import os
import yaml
from dataclasses import dataclass, field

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROFILES_DIR = os.path.join(REPO_ROOT, "profiles")

REQUIRED_KEYS = {"name", "languages", "captions", "music_dir", "sfx_dir", "title_style"}


@dataclass
class Profile:
    name: str
    languages: dict
    captions: dict
    music_dir: str
    sfx_dir: str
    default_effects: list = field(default_factory=list)
    watermark: str | None = None
    disclaimer: str | None = None
    title_style: dict = field(default_factory=dict)

    def voice_for(self, lang: str = "en"):
        if lang not in self.languages:
            raise ValueError(f"Profile '{self.name}' has no '{lang}' voice config")
        return self.languages[lang]["voice"], self.languages[lang]["speed"]


def list_profiles() -> list[str]:
    return sorted(
        f[:-5] for f in os.listdir(PROFILES_DIR) if f.endswith(".yaml")
    )


def load_profile(name: str) -> Profile:
    path = os.path.join(PROFILES_DIR, f"{name}.yaml")
    if not os.path.isfile(path):
        available = ", ".join(list_profiles())
        raise FileNotFoundError(f"No profile '{name}' at {path}. Available: {available}")

    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)

    missing = REQUIRED_KEYS - data.keys()
    if missing:
        raise ValueError(f"Profile '{name}' missing required keys: {missing}")

    return Profile(
        name=data["name"],
        languages=data["languages"],
        captions=data["captions"],
        music_dir=os.path.join(REPO_ROOT, data["music_dir"]),
        sfx_dir=os.path.join(REPO_ROOT, data["sfx_dir"]),
        default_effects=data.get("default_effects", []),
        watermark=data.get("watermark"),
        disclaimer=data.get("disclaimer"),
        title_style=data["title_style"],
    )
