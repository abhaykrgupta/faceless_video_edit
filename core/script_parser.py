"""Parse script.txt into Scene objects: one scene per blank-line-separated paragraph,
with optional leading [tag] tokens (effects, sfx, voice override, emotion override)."""
import re
from dataclasses import dataclass, field

TAG_RE = re.compile(r"^\s*\[([^\]]+)\]\s*")
KNOWN_EFFECTS = {"shake", "pan-left", "pan-right", "flash", "flicker", "zoom-in", "zoom-out"}


@dataclass
class Scene:
    index: int
    text: str
    effects: list = field(default_factory=list)
    sfx: list = field(default_factory=list)
    voice: str | None = None
    emotion: str | None = None


def _parse_tags(paragraph: str):
    """Strip leading [tag] tokens from paragraph, return (tags, remaining_text)."""
    tags = []
    rest = paragraph
    while True:
        m = TAG_RE.match(rest)
        if not m:
            break
        tags.append(m.group(1).strip())
        rest = rest[m.end():]
    return tags, rest.strip()


def parse_script(path: str) -> list[Scene]:
    raw = open(path, encoding="utf-8").read()
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", raw) if p.strip()]

    scenes = []
    for i, para in enumerate(paragraphs):
        tags, text = _parse_tags(para)
        scene = Scene(index=i, text=text)
        for tag in tags:
            if tag in KNOWN_EFFECTS:
                scene.effects.append(tag)
            elif tag.startswith("sfx:"):
                scene.sfx.append(tag.split(":", 1)[1])
            elif tag.startswith("voice:"):
                scene.voice = tag.split(":", 1)[1]
            elif tag.startswith("emotion:"):
                scene.emotion = tag.split(":", 1)[1]
            # unknown tags are ignored silently, not a hard failure
        if not scene.text:
            raise ValueError(f"Scene {i} has no narration text after stripping tags: {para!r}")
        scenes.append(scene)

    if not scenes:
        raise ValueError(f"No scenes found in {path}")
    return scenes
