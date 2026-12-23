# Smart Profiles — Plan

This replaces any earlier plan for the "profiles drive everything automatically" feature.
Work proceeds one checklist step at a time: build, test, tick it here, report what to check, STOP for "ok".

## Goal
Choosing a profile automatically decides voice, speed, pauses, image pace, motion, transitions
and captions, with no tags needed. Images change fast. Works for any length from 15s to 10min,
in reel and long format.

## Rules
- All values live in one config file per profile. No profile names hardcoded in the pipeline.
  A new config file = a new profile in the dropdown.
- Priority: manual tags in script > UI settings > profile config. A manual effect/motion tag
  replaces the automatic animation for that scene only.
- One image per scene, as today.
- Same script + images + settings = same video. Seed = hash of the script, so different videos
  get different motion order (but reruns of the same script are reproducible).
- Out of scope: keyword-based effects, LLM calls, characters, image generation, other profiles.

## Profile table

| name | voice (en) | voice (hi) | speed | pause between scenes | max shot: short / long |
|---|---|---|---|---|---|
| emotional | af_bella | hf_alpha | 0.90 | 0.6s | 3.5s / 4.5s |
| mystery | am_adam | hf_alpha | 0.92 | 0.5s | 3.2s / 4.0s |
| pets | bf_emma | hf_alpha | 1.05 | 0.25s | 2.8s / 3.5s |
| motivational | am_fenrir | hm_omega | 1.00 | 0.35s | 2.2s / 3.0s |
| facts | am_puck | hm_psi | 1.12 | 0.15s | 2.0s / 2.8s |

"Pause" = total silence between two scenes.

## Timing engine
- Generate all voice first, measure the real total length, then plan shots. Never assume length.
- <=90s: short value. >=180s: long value. In between: interpolate.
- First 15s of every video always use the short value.
- UI "Image pace": Fast (default, x1.0), Normal (x1.3), Slow (x1.7) — multiplies max shot.
- shots per scene = ceil(narration seconds / max shot), split ~equally, cut on nearest word boundary.
- No shot under 1.2s. Max 3 shots per image. If a scene needs more: lengthen its shots instead and
  warn ("Scene 7 is 20s with one image. Split it or add images."). Never fail the render for this.

## Framing (global engine rule, not per-profile)
- Shots of one scene reuse the same image, different framing: A = full 1.0x, B = closer 1.2x,
  C = medium 1.1x with a pan. Start with A, vary order after that by seed.
- Total zoom 1.0x-1.3x. Never show black edges. Crop anchor: centre x, 55% down.
- Don't start two consecutive scenes with the same motion.
- If image aspect doesn't match format: fit over a blurred copy of itself instead of hard-cropping.

## Automatic animation (by position, not by words) — per profile
- **emotional**: push-in 6%/shot. Crossfade 0.6s between scenes. Last scene: slow zoom-out.
  No flash or shake.
- **mystery**: push-in 8%/shot. Crossfade 0.5s. First scene: flicker. Last scene: very slow push-in.
- **pets**: pan-left/pan-right/zoom-in 8% mixed. Crossfade 0.25s. No flash or shake.
- **motivational**: fast zoom-in 10% ease-out. Hard cuts. White flash 0.15s on first+last scene
  only. Whoosh every 3rd scene change.
- **facts**: punch-in 1.0x->1.12x in 0.25s then slight drift. Hard cuts. Whoosh every 2nd scene
  change. Extra punch-in when a number is spoken.
- Between shots of the same scene: 0.3s crossfade for emotional/mystery, hard cut for the rest.
- Max 3 whooshes/minute in videos above 90s.
- Scene crossfades happen inside the pause, never shift audio or captions.

## Captions
- emotional/mystery/pets: 3 words, current style.
- motivational: 2 words, larger, pop-in 0.9x->1.0x in 0.1s.
- facts: same as motivational + numbers highlighted.
- Always the original script words, never Whisper's text (already built, must keep working).

## Music
- Play music only if the profile's `music_dir` has files.
- Synthetic drone fallback is **mystery only**. Other profiles get silence if no music files.

## Stability (M1, 8GB)
- Stream frames to ffmpeg. Keep only current+next shot images in memory.
- Run voice and Whisper scene by scene; unload each model before video render starts.
- Cache voice + timing per scene so a failed/repeated render continues instead of restarting.
- Calculate every timestamp from absolute audio position so long videos don't drift.

## Unified per-profile config schema (design decision, so no profile names are hardcoded)
Every profile YAML gets the same shape; different profiles just set different values/nulls.
Relevant new top-level keys beyond what already exists (`languages`, `captions`, `title_style`,
`music_dir`, `sfx_dir`, `watermark`, `disclaimer`):
- `pause_between_scenes` (float, seconds)
- `max_shot_seconds: {short, long}` (floats)
- `drone_fallback` (bool) — true only for mystery
- `animation:` block — `motion_mix` (list of push_in/pan_left/pan_right/punch_in), `push_in_pct`,
  `punch_in` (null or `{from, to, duration, drift}`), `ease` (linear/ease_out), `shot_transition`
  (crossfade/hard_cut), `shot_crossfade_sec`, `scene_transition`, `scene_crossfade_sec`,
  `first_scene_override`, `last_scene_override`, `flash` (null or `{scenes, duration, color}`),
  `flicker_allowed`, `shake_allowed`, `whoosh_every_n_scenes`, `max_whoosh_per_minute`,
  `extra_punch_on_numbers`
- `captions` gains: `words_per_chunk`, `pop_in` (null or `{from, to, duration}`), `highlight_numbers`
- `default_effects` (legacy field) is **removed** — it was dead config, never read by any code.
  `animation.motion_mix` replaces its purpose.

`motivational`/`facts` get newly-designed caption/title colors (no palette was specified) —
flagged for your tuning pass in step 6e.

## Step 4 implementation notes (simplifications, for your step 6e tuning pass)
- Motion type is chosen **per scene** (applies to all its shots), not per shot -- this is what
  makes "don't start two consecutive scenes with the same motion" clean to guarantee.
- facts' "extra punch-in when a number is spoken" is a small +0.03 zoom bump near the number
  word's timestamp, layered on top of the base punch-in -- a deliberately cheap version.
- Blur-vs-crop decision uses a 20%-crop tolerance threshold (my own calibration, not specified).
- Caption `words_per_chunk` / `pop_in` / `highlight_numbers` are **not wired yet** -- captions
  still render as fixed 3-word chunks regardless of profile. That's step 5 scope.
- Hard-cut profiles (motivational, facts) still get the trailing pause as held-frame time on the
  last shot before the hard cut (no visual crossfade, since hard_cut means no blending) -- audio
  pause is still real.

## Nothing existing may break
- Before step 1: commit current state, run existing tests, render `projects/_sample` as baseline.
- After every step: re-run baseline + English, Hindi, reel, long, captions on/off, manual tags,
  hook title, CLI and web UI.
- If something that worked before fails, fix it before ticking the step.
- With "Auto animation" off, motion/transitions work exactly as today.

## Steps

- [x] **Step 1 — Config**: all values in 5 profile configs, with validation and clear errors.
      No visual change yet. *(done 2026-12-23)*
- [x] **Step 2 — Voice**: apply voice/speed/pauses, with per-scene caching. Check caption sync
      in English and Hindi. *(done 2026-12-23)*
- [x] **Step 3 — Timing engine**: length measurement, shot splitting, image pace, warnings.
      Unit tests for 15s, 60s, 3min, 7min, 10min timelines. *(done 2026-12-23)*
- [x] **Step 4 — Animation**: framing, motion, transitions, flash, flicker, whoosh. Check for
      black edges and audio drift. *(done 2026-12-23)*
- [x] **Step 5 — UI and captions**: profile auto-sets voice/speed/caption style, still overridable.
      Add "Image pace" + "Auto animation" checkbox (default on). Show scene/image counts + warnings.
      *(done 2026-12-23)*
- [ ] **Step 6 — Final test**
  - [ ] 6a. Render `projects/emotional02` in all 5 profiles (ask for files if missing).
  - [ ] 6b. Render 3min + 7min videos in emotional and facts, long format, + one 7min Hindi video
        (repeat scenes to reach length).
  - [ ] 6c. Report table: length, shots, avg shot seconds, render time, peak memory, caption sync
        error at start/middle/end.
  - [ ] 6d. Targets: sync error < 0.1s, render time < 2min per minute of video. Profile and fix
        the slowest part if missed.
  - [ ] 6e. You watch, give tuning changes -> config files only.

## Known baseline data point going in
Step 14 (prior plan) measured a real 52s Hindi script at **7m06s wall-clock (~8.25x realtime)**
with captions on — well over the 1-2 min/min target this plan also uses. This is the speed floor
step 6d needs to beat; profiling will likely be needed, probably Whisper alignment and/or the
per-frame outline-text drawing.
