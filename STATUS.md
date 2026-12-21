# Status — Faceless Video Tool

Last updated: 2026-12-21 (after Devanagari caption/title font fix)

This file is updated after every work session so you can check progress without re-reading the whole chat. See `PROJECT.md` for the full spec.

## Complete & verified

| Area | What works | How it was verified |
|---|---|---|
| Script parsing | `script.txt` -> scenes, `[tag]` extraction (effects, sfx, voice, emotion) | unit-run on sample script |
| Profiles | `mystery`/`emotional`/`pets` YAML, en+hi voice/speed, caption/title style, disclaimer | all 3 load and validate |
| TTS | Kokoro-onnx, 54 voices, en+hi, per-scene `[voice:]`/`[emotion:]` overrides, voice/speed override params | real audio generated, Hindi confirmed |
| Captions | faster-whisper word timing, **aligned back onto the original script words** (Whisper's own transcription is never shown — e.g. "ten" stays "ten", not "10"; also confirmed correct for Devanagari script) | tested on "ten years" case and a Hindi 2-scene script, confirmed fixed |
| Caption rendering | 3-word chunks, active word yellow, black outline, auto-shrink. `--lang hi` auto-switches to **Noto Sans Devanagari** (free, OFL, variable font pinned to bold weight 700) for both captions and hook title | rendered + visually inspected, ligatures/conjuncts render correctly |
| Motion | Alternating zoom in/out (floor 1.0x), crossfade, pan-left/right override | rendered + visually inspected |
| Effects | `[shake]`, `[flash]`, `[flicker]`, `[pan-left/right]`, `[sfx:name]` (real file or synthesized fallback blip), per-script seeded RNG for variety | flash/shake/sfx confirmed (sfx via measured amplitude spike) |
| Hook title | Wrapped, boxed, fades out, cuts off after ~3s | rendered + visually inspected |
| Background audio | Profile `music_dir` track, or synthetic drone fallback (no real music files yet — your choice), mixed low under voice with clipping guard | drone audibly mixed, levels checked |
| Full render pipeline | `core/render.py`: parse -> TTS -> whisper align -> compositor -> audio mix -> ffmpeg mux -> `final.mp4` | 4+ full end-to-end renders on sample script |
| CLI | `make_video.py script.txt --profile X --format reel\|long --lang en\|hi --hook "..." --voice NAME --speed N [--images DIR] [--out PATH]` | ran repeatedly, all flags exercised |
| **Web UI backend** | FastAPI app: `/api/profiles`, `/api/voices`, `/api/voice_sample/{voice}`, `/api/render` (background job, threaded), `/api/jobs/{id}` (stage+percent polling), `/api/recent` | full render driven via `curl` end-to-end: job queued -> progress through parsing/voice/captions/video/audio/mux -> done -> video served at `/media/projects/...` -> appeared in recent list. Mismatch error case also confirmed ("3 scenes in script, 2 images in ..."). |
| Launcher | `Start Video Tool.command` — activates venv, starts uvicorn on :8000, opens browser | executable, not yet double-clicked by you |

## Not yet verified
- **Web UI frontend JS has not been exercised in an actual browser** — only the backend API was tested via `curl`. Specifically unverified: drag-to-reorder thumbnails, the "Preview voice" button, the live progress bar polling loop, and the recent-videos click-to-load behavior. Please open it and click around; report anything broken.

## Known issues / limitations (carry these in mind)
- PyAV pinned to `av==13.1.0` in `requirements.txt` — newer PyAV breaks faster-whisper's audio decode. Don't let `pip install -U` drift this.
- `[emotion:]` tags are a speed-multiplier hack, not real emotional TTS (Kokoro has no emotion conditioning).
- No real music/sfx asset files yet — silence + synthetic drone + synthetic sfx blips only, by your choice (step 12 decision).
- Watermark field exists in profile schema but is unused (skipped for v1, by your choice).
- Harmless `objc[...]: Class AVFFrameReceiver...` duplicate-symbol warning prints on every run (cv2 and av both bundle `libavdevice`) — ignorable noise, not a crash.
- Render speed has only been benchmarked on an 11-second synthetic clip (~30s wall-clock including one-time model loads). Not yet benchmarked against the 1-2 min/min target on a real 60-90s script — that's step 14.

## Not started yet
- Step 14: end-to-end render + speed benchmark on your real script (waiting on `projects/test01/script.txt` + `projects/test01/images/`).
- Step 15 / later phases: stock mode (Pexels), clip mode (AI image-to-video).
- `--list-voices` CLI audition command (web UI's voice preview covers this need for now).
- Real licensed music/sfx asset files.

## How to run it
**CLI:**
```bash
cd "/Users/abhaygupta/Desktop/video software"
source .venv/bin/activate
python3 make_video.py projects/<job>/script.txt --profile mystery --format reel --hook "..."
```

**Web UI:** double-click `Start Video Tool.command` in Finder (or see chat for manual steps). Opens http://localhost:8000.
