# Faceless Video Tool — Project Spec

## 1. Goal
Local, free, offline-first CLI tool that turns `script.txt` + images into a finished MP4
(Reel/Short or long-form), for multiple Facebook pages / YouTube channels, each with its
own visual/voice "profile". Runs on Mac M1, no cloud APIs required for the core path.

## 2. Confirmed environment
- macOS M1 (arm64), Homebrew present.
- Python 3.13.3 at `/opt/homebrew/bin/python3`.
- ffmpeg 8.1.2 at `/opt/homebrew/bin/ffmpeg`.
- Not a git repo yet (will init).
- **Prototype `make_video.py` not found on disk** — not attached as actual file content,
  only described. Need it pasted/placed in repo before refactor step, OR rebuild from the
  description in this spec (acceptable fallback — see Open Questions).

## 3. Scope & phasing
| Phase | Mode | Status |
|---|---|---|
| 1 | **image mode** (script + images/ folder) | Build first — validation priority |
| 2 | audio-only mode (script → MP3) | Cheap byproduct of phase 1 internals |
| 3 | stock mode (Pexels API, script only) | After image mode is solid |
| 4 | clip mode (AI image-to-video, Colab) | Later, separate from this repo's render core |

Validation gate: ship image-mode reels first, post 10–15, check retention before
investing in captions-perfection / effects variety / stock mode.

## 4. Content context (not code, but drives defaults)
- Channels/niches: (1) mysteries/history/"did you know", dark navy+gold; (2) emotional
  stories (sacrifice, karma, justice, love-twist), fictional — must be labeled fictional;
  (3) pet loyalty/rescue; (4) later: family-safe AI animal cartoons (not "made for kids").
- Formats: 30–90s Reels/Shorts (growth) + 10–15min long-form (revenue) + Shorts cut from
  long-form. Cross-post FB + YouTube.
- Two reference styles: (a) narrated photo-style AI images, slow zoom, word-by-word
  centered captions, yellow active word; (b) 2D cartoon horror, consistent characters,
  image-to-video, phone/chat UI overlays, twist ending. Style (a) = this tool's phase 1.
- Platform-safety defaults baked into every profile: fictional-story disclaimer for
  emotional niche, AI-label flag, only free-licensed music, unique script/visuals per
  video (no raw reuse of others' content).

## 5. Architecture

**UI decision:** local web UI (FastAPI backend + plain HTML/JS frontend, no build step).
Browser page lets you: pick script.txt (upload or path), pick images/ folder, pick
profile (dropdown), pick format (reel/long), pick/audition voice (play sample clips),
hit Render, see progress, play/download the finished MP4. CLI (`make_video.py`) stays as
the underlying engine — the web UI is a thin wrapper that calls the same render function,
so headless/scripted use still works without the browser.

```
video_tool/
  make_video.py           # CLI entrypoint (argparse): script.txt --profile X --format Y
  webui/
    server.py              # FastAPI app: routes for list profiles, list/sample voices,
                             #   upload script+images, start render job, poll status, serve output
    static/
      index.html            # single page: form + progress + player
      app.js
      style.css
  core/
    script_parser.py      # parse scenes + [tags] from script.txt
    tts.py                # kokoro-onnx wrapper: text -> wav + duration, per-scene, per-voice tag
    captions.py            # whisper word-timestamps -> 3-word caption chunks
    images.py              # load/sort images, cover-resize to target aspect
    motion.py               # zoom (alternating, floor 1.0x), pan, shake, crossfade — randomized per video
    effects.py              # flash/glitch/flicker tag handlers, sfx mixing
    audio_mix.py            # voice + bg music + sfx -> master audio track
    captions_render.py      # draw caption text onto frames (PIL)
    compositor.py           # frame generator -> pipes to ffmpeg (libx264 veryfast)
    render.py               # orchestrates: scenes -> clips -> concat -> mux audio -> output
  profiles/
    mystery.yaml
    emotional.yaml
    pets.yaml
    _schema.md             # documents all profile keys
  assets/
    music/<profile>/...
    sfx/...                # whoosh, heartbeat, creak, flash, shake
    fonts/...
  models/
    kokoro-int8.onnx, voices-v1.0.bin   # downloaded once, gitignored
  projects/
    <job-name>/
      script.txt
      images/
      out/final.mp4
  tests/
PROJECT.md
README.md
requirements.txt
.gitignore
```

Pipeline (image mode):
1. Parse script → list of `Scene{text, tags, voice_override}`.
2. TTS each scene with Kokoro → wav + exact duration.
3. (If captions need exact sync) run faster-whisper on each scene wav → word timestamps.
4. For each scene: load matched image, render N frames at target fps for scene duration,
   apply zoom/pan/shake per motion plan, burn caption chunks timed to whisper words,
   crossfade into next scene's first frames.
5. Pipe frames to one ffmpeg process (image2pipe → libx264 veryfast) for video-only track.
6. Build master audio: concat scene wavs + bg music (ducked) + sfx at tag timestamps.
7. Mux video + audio → final MP4. Optionally burn hook title for first ~3s as an overlay layer.
8. Optional: auto-cut a 30–60s vertical teaser from a long-form render (phase 1.5, stretch).

## 6. Channel profile schema (draft, finalize in `_schema.md`)
```yaml
name: emotional
voice: af_bella          # kokoro voice id, default
speed: 1.0
captions:
  font: Montserrat-Bold
  size_ratio: 0.055       # of frame height, auto-shrink below this
  color: "#FFFFFF"
  highlight_color: "#FFD700"
  outline_color: "#000000"
  outline_px: 3
music_dir: assets/music/emotional
sfx_dir: assets/sfx
default_effects: [zoom, crossfade]
watermark: null           # path to logo png, optional
output_dir: projects/{job}/out
disclaimer: "Fictional story."   # auto-burned/caption note for this niche
title_style:
  font: Montserrat-ExtraBold
  color: "#FFFFFF"
  bg: "#00000080"
```

## 7. Key technical decisions
- **TTS**: `kokoro-onnx` (int8 quant) — offline, free, 54 voices. Download model + voices
  bin from `thewh1teagle/kokoro-onnx` GitHub releases into `models/`.
- **Caption timing**: `faster-whisper` (CTranslate2, fast on M1 CPU/Metal via CT2) run
  per-scene on the generated voice wav (short clips → fast, and we already know the
  text, so we can force-align rather than fully transcribe — reduces WER risk).
- **Rendering**: Pillow for frame compositing + numpy for motion math, piped into a single
  long-running ffmpeg process via stdin (image2pipe, `-f rawvideo` or `-f image2pipe`),
  `-c:v libx264 -preset veryfast -crf` for speed; keep prototype's approach.
- **Randomization**: seeded per-video RNG (seed = hash of script path + timestamp) picking
  zoom direction, transition type, pan/shake usage within profile's `default_effects` pool,
  so repeat runs are reproducible but different scripts/videos vary.
- **Stock mode (phase 3)**: Pexels API free tier, keyword extraction from scene text
  (simple noun/keyword heuristic or small local model), cached downloads.
- **Config format**: YAML (PyYAML) for profiles — Node/React background but team is fine
  with Python; YAML chosen over JSON for human-editable comments.
- **No cloud dependency** in phases 1–3 except optional Pexels (stock mode only).

## 8. Open questions
1. RESOLVED — rebuild `make_video.py` from spec (no original file on disk).
2. RESOLVED — build profiles for all three channels (mystery, emotional, pets) from the start.
3. RESOLVED — English + Hindi voice support both wired from the start.
4. RESOLVED — default voices: mystery `am_adam`@0.95, emotional `af_bella`@1.0,
   pets `bf_emma`@1.0, hindi `hf_alpha`@1.0. Plus: `--list-voices` samples all 54 Kokoro
   voices for audition/picking; `[emotion:sad|excited|...]` scene tag = crude speed/pitch
   preset (Kokoro has no native emotion conditioning — flagged, not real emotional TTS).
5. RESOLVED — both Reel and long-form supported from day one, chosen via UI/flag.
5b. RESOLVED — local web UI (FastAPI) for picking script/profile/format/voice + render +
   preview, with CLI as the underlying engine (see §5).
6. RESOLVED — output to `~/Desktop/video software/projects/<job>/out/`.
7. RESOLVED — skip watermark for v1 (field stays in schema, unused).
8. RESOLVED — no music/sfx assets yet; v1 ships silent bg track + synthetic drone fallback only.
6. Exact folder layout / where should finished MP4s land (iCloud synced folder? plain local)?
7. Do you already have logo/watermark PNGs per page, or skip watermark for v1?
8. Music/SFX assets — do you have files ready to drop in `assets/music/*` and `assets/sfx/`,
   or should v1 ship with silence + the synthetic drone fallback only?

## 9. Build plan (step-by-step, one step at a time, wait for confirmation each time)
1. Repo scaffold: folders, git init, `.gitignore`, `requirements.txt`, venv.
2. Get/port prototype `make_video.py` into repo as baseline reference (do not refactor yet).
3. Install deps: kokoro-onnx, download int8 model + voices bin, smoke-test TTS alone.
4. `script_parser.py`: scene + tag parsing, unit-testable, no video yet.
5. `profiles/`: YAML schema + loader + one real profile (first channel).
6. Port TTS generation into `core/tts.py` using profile voice/speed, per-scene wav output.
7. Port image loading + cover-resize + alternating zoom + crossfade into `core/images.py` /
   `core/motion.py`, driven by actual per-scene audio durations.
8. Integrate `faster-whisper` word timestamps; replace prototype's approximate caption
   timing in `core/captions.py`.
9. Caption rendering: 3-word chunks, yellow active word, outline, auto-shrink — port +
   clean into `core/captions_render.py`.
10. Hook title overlay (first ~3s), profile-driven title style.
11. ffmpeg piping + audio mux into `core/compositor.py` + `core/render.py`; wire CLI
    (`make_video.py script.txt --profile X --format reel|long`).
12. Background music ducking + synthetic drone fallback, profile `music_dir`.
13. Effect tags: pan/shake/flash/flicker + sfx-from-tag; randomization layer.
14. End-to-end test on a real script for channel #1; measure render speed vs 1–2min/min target.
15. (Phase 3, later) stock mode via Pexels. (Phase 4, later) clip mode notes only.

## 10. Risks / flags
- Whisper force-alignment on very short per-scene clips can still drift on numbers/names —
  verify manually on first few outputs before trusting captions blindly.
- Kokoro model files are large-ish binary — must be `.gitignore`d, not committed.
- Mixing kids-adjacent "animal cartoon" content (phase 4) needs explicit non-"made for
  kids" tagging on upload — tool won't set that automatically; flag at upload time, not render time.
- PyAV 19.x breaks faster-whisper's `decode_audio()` (removed `metadata_errors` kwarg) —
  pinned `av==13.1.0` in requirements.txt. Don't let `pip install -U` drift this back up.

