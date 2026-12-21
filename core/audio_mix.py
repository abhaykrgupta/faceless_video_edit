"""Background music (profile's music_dir) or synthetic drone fallback, mixed low under voice."""
import os
import numpy as np
import soundfile as sf

MUSIC_EXTS = {".wav", ".mp3", ".flac", ".m4a"}
MUSIC_GAIN_DB = -22.0


def _db_to_linear(db: float) -> float:
    return 10 ** (db / 20)


def list_music_files(profile) -> list[str]:
    d = profile.music_dir
    if not os.path.isdir(d):
        return []
    return sorted(
        os.path.join(d, f) for f in os.listdir(d)
        if os.path.splitext(f)[1].lower() in MUSIC_EXTS
    )


def _resample(data: np.ndarray, orig_sr: int, target_sr: int) -> np.ndarray:
    if orig_sr == target_sr:
        return data
    n_out = round(len(data) * target_sr / orig_sr)
    x_old = np.linspace(0, 1, len(data), endpoint=False)
    x_new = np.linspace(0, 1, n_out, endpoint=False)
    return np.interp(x_new, x_old, data)


def synth_drone(duration_sec: float, sr: int = 24000) -> np.ndarray:
    """Low ambient drone fallback: a few detuned sine waves + slow amplitude wobble."""
    n = round(duration_sec * sr)
    t = np.arange(n) / sr
    freqs = [55.0, 82.5, 110.0]
    drone = np.zeros(n)
    for f in freqs:
        drone += np.sin(2 * np.pi * f * t)
    drone /= len(freqs)

    wobble = 0.85 + 0.15 * np.sin(2 * np.pi * 0.07 * t)
    drone *= wobble

    peak = np.max(np.abs(drone)) or 1.0
    return (drone / peak).astype(np.float32)


def _loop_or_trim(data: np.ndarray, n: int) -> np.ndarray:
    if len(data) >= n:
        return data[:n]
    reps = int(np.ceil(n / len(data)))
    return np.tile(data, reps)[:n]


def build_background_track(profile, duration_sec: float, sr: int = 24000) -> np.ndarray:
    """Picks the first track in the profile's music_dir, or falls back to the synthetic drone."""
    files = list_music_files(profile)
    if files:
        data, orig_sr = sf.read(files[0])
        if data.ndim > 1:
            data = data.mean(axis=1)
        data = _resample(data, orig_sr, sr)
    else:
        data = synth_drone(duration_sec, sr)

    n = round(duration_sec * sr)
    return _loop_or_trim(data, n)


def mix_voice_and_music(voice: np.ndarray, music: np.ndarray, music_gain_db: float = MUSIC_GAIN_DB) -> np.ndarray:
    n = min(len(voice), len(music))
    mixed = voice[:n] + music[:n] * _db_to_linear(music_gain_db)
    peak = np.max(np.abs(mixed))
    if peak > 1.0:
        mixed = mixed / peak
    return mixed.astype(np.float32)


SFX_GAIN_DB = -6.0


def synth_sfx_blip(duration: float = 0.25, sr: int = 24000, base_freq: float = 180.0) -> np.ndarray:
    """Short decaying tone+noise burst, used when no real sfx file exists for a [sfx:name] tag."""
    n = round(duration * sr)
    t = np.arange(n) / sr
    env = np.exp(-t * 18)
    tone = np.sin(2 * np.pi * base_freq * t) * env
    noise = np.random.default_rng(0).uniform(-1, 1, n) * env * 0.3
    sig = tone + noise
    peak = np.max(np.abs(sig)) or 1.0
    return (sig / peak).astype(np.float32)


def find_sfx_file(profile, name: str) -> str | None:
    d = profile.sfx_dir
    if not os.path.isdir(d):
        return None
    for f in os.listdir(d):
        base, ext = os.path.splitext(f)
        if base.lower() == name.lower() and ext.lower() in MUSIC_EXTS:
            return os.path.join(d, f)
    return None


def load_or_synth_sfx(profile, name: str, sr: int = 24000) -> np.ndarray:
    path = find_sfx_file(profile, name)
    if path is None:
        return synth_sfx_blip(sr=sr)
    data, orig_sr = sf.read(path)
    if data.ndim > 1:
        data = data.mean(axis=1)
    return _resample(data, orig_sr, sr)


def overlay_sfx(track: np.ndarray, sfx: np.ndarray, start_sample: int, gain_db: float = SFX_GAIN_DB) -> np.ndarray:
    gain = _db_to_linear(gain_db)
    start_sample = max(0, start_sample)
    end = min(len(track), start_sample + len(sfx))
    seg_len = end - start_sample
    if seg_len <= 0:
        return track
    track = track.copy()
    track[start_sample:end] += sfx[:seg_len] * gain
    peak = np.max(np.abs(track))
    if peak > 1.0:
        track = track / peak
    return track
