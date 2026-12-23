# Status — Faceless Video Tool

Last updated: 2026-12-23 (after Smart Profiles step 2: voice/pauses/caching)

**Smart Profiles feature in progress** — see `PROFILES_PLAN.md` for the full spec and checklist.
This replaces any earlier plan for voice/motion/caption automation. Currently on step 2 of 6.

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
| **Web UI backend** | FastAPI app: `/api/profiles`, `/api/voices`, `/api/voice_sample/{voice}`, `/api/render` (background job, threaded), `/api/jobs/{id}` (stage+percent polling), `/api/recent` | full render driven via `curl` end-to-end: job queued -> progress through parsing/voice/captions/video/audio/mux -> done -> video served at `/media/projects/...` -> appeared in recent list. Mismatch error case also confirmed ("3 scenes in script, 2 images in ..."). You've also successfully run it yourself (2 renders found in `projects/`). |
| Launcher | `Start Video Tool.command` — activates venv, starts uvicorn on :8000, opens browser | you've used it successfully |
| **Captions on/off toggle** | CLI `--no-captions`; web UI checkbox (default on), preference remembered per profile via browser `localStorage`. When off, the whisper alignment step is skipped entirely (not just hidden) | CLI: 33s -> 11s render with `--no-captions` on the same sample, confirmed whisper stage genuinely skipped. Web UI: confirmed via API that the "captions" progress stage disappears entirely when off. |
| **Smart Profiles step 1 (config)** | Unified schema across 5 profiles (mystery, emotional, pets + new motivational, facts): `pause_between_scenes`, `max_shot_seconds{short,long}` (+ `Profile.max_shot_for()` interpolation), `drone_fallback` flag, `animation` block (motion_mix/push_in/punch_in/transitions/flash/whoosh/etc.), `captions.words_per_chunk`/`pop_in`/`highlight_numbers`. Dead `default_effects` field removed (was never read anywhere). Render pipeline untouched — new fields load but aren't consumed yet. | All 5 profiles load + validate; 5 deliberately-broken configs each produced a clear, specific error; full render regression-tested: mystery+emotional (en), pets (hi), **both new profiles** (motivational en, facts hi) all rendered successfully end-to-end, plus `--no-captions` and the web UI `/api/profiles` endpoint. Nothing that worked before broke. |
| **Smart Profiles step 2 (voice/pauses/cache)** | `pause_between_scenes` is now real: inserted as silence between scenes in the final audio, and each scene's video duration is extended to match (so A/V never drift). New `core/cache.py`: per-scene TTS wav + Whisper word-timing cache keyed by (scene text, voice, speed, lang) at repo-level `.cache/scenes/` (gitignored) — survives across jobs/retries, not just within one job dir. | Measured exact duration math: voice-only sum + (n-1)*pause == both the voice track AND final mp4 duration, to the millisecond. Cold-cache render 28.7s -> warm-cache (same script) 13.3s, confirming TTS+Whisper genuinely skipped on repeat. Captions checked frame-by-frame in English and Hindi right before/during/after the pause boundary — correct scene text, correct highlight, no desync, no garbage during the pause (last caption just lingers, which is fine). `--no-captions` still works (now 4.8s total thanks to cache too). |

## Not yet verified
- You've successfully rendered through the actual web UI (2 completed jobs found on disk), so the core flow works. Not yet explicitly confirmed: drag-to-reorder thumbnails, the "Preview voice" button, and the recent-videos click-to-load behavior. The new captions checkbox hasn't been clicked by you yet either (backend-tested via `curl` only).

## Known issues / limitations (carry these in mind)
- **If the web server is already running when backend code changes (`core/*.py`, `webui/server.py`), you must restart it** (quit the "Start Video Tool.command" Terminal window and relaunch it) — uvicorn doesn't hot-reload, so a running server silently keeps executing the old code even though new form fields are sent to it. Caught this exact issue testing the captions toggle.
- PyAV pinned to `av==13.1.0` in `requirements.txt` — newer PyAV breaks faster-whisper's audio decode. Don't let `pip install -U` drift this.
- `[emotion:]` tags are a speed-multiplier hack, not real emotional TTS (Kokoro has no emotion conditioning).
- No real music/sfx asset files yet — silence + synthetic drone + synthetic sfx blips only, by your choice (step 12 decision).
- Watermark field exists in profile schema but is unused (skipped for v1, by your choice).
- Harmless `objc[...]: Class AVFFrameReceiver...` duplicate-symbol warning prints on every run (cv2 and av both bundle `libavdevice`) — ignorable noise, not a crash.
- **Render speed is well over the 1-2 min/min target**: a real 52s Hindi script took 7m06s (~8.25x realtime) end-to-end with captions on. Likely culprits: Whisper alignment and/or per-frame outline-text drawing. This needs profiling/fixing — tracked as the step 6d target in `PROFILES_PLAN.md`.

## Not started yet
- Smart Profiles steps 2-6 (voice/pauses, timing engine, animation, UI, final test) — see `PROFILES_PLAN.md`.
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
