"""Word-level timestamps via faster-whisper, aligned back onto the ORIGINAL script words
(never Whisper's own transcription) and chunked into 3-word caption groups."""
import re
import difflib
from faster_whisper import WhisperModel

MODEL_SIZE = "small"
_model = None


def get_whisper():
    global _model
    if _model is None:
        _model = WhisperModel(MODEL_SIZE, device="cpu", compute_type="int8")
    return _model


def get_word_timestamps(wav_path: str, language: str = "en") -> list[dict]:
    """Raw Whisper output: [{text, start, end}] in seconds, relative to the scene wav."""
    model = get_whisper()
    segments, _ = model.transcribe(wav_path, language=language, word_timestamps=True)
    words = []
    for seg in segments:
        for w in seg.words:
            text = w.word.strip()
            if text:
                words.append({"text": text, "start": w.start, "end": w.end})
    return words


def _normalize(word: str) -> str:
    return re.sub(r"[^\w']", "", word).lower()


def align_words_to_script(script_text: str, whisper_words: list[dict]) -> list[dict]:
    """Returns [{text, start, end}] using the script's own words, timed via Whisper's
    word timestamps. Whisper's transcribed text is used only to align, never displayed
    (it mangles numbers, e.g. 'ten' -> '10')."""
    script_words = script_text.split()
    if not script_words:
        return []
    if not whisper_words:
        return [{"text": w, "start": 0.0, "end": 0.2} for w in script_words]

    norm_script = [_normalize(w) for w in script_words]
    norm_whisper = [_normalize(w["text"]) for w in whisper_words]
    sm = difflib.SequenceMatcher(a=norm_script, b=norm_whisper, autojunk=False)

    aligned = [None] * len(script_words)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                w = whisper_words[j1 + k]
                aligned[i1 + k] = {"start": w["start"], "end": w["end"]}
        elif tag == "replace" and j2 > j1:
            n_script = i2 - i1
            t0 = whisper_words[j1]["start"]
            t1 = whisper_words[j2 - 1]["end"]
            step = (t1 - t0) / n_script
            for k in range(n_script):
                aligned[i1 + k] = {"start": t0 + step * k, "end": t0 + step * (k + 1)}
        # 'delete' (script words with no whisper match) and zero-width 'replace'
        # are left None and filled from neighbors below.

    for i, a in enumerate(aligned):
        if a is not None:
            continue
        prev = next((aligned[k] for k in range(i - 1, -1, -1) if aligned[k]), None)
        nxt = next((aligned[k] for k in range(i + 1, len(aligned)) if aligned[k]), None)
        if prev and nxt:
            aligned[i] = {"start": prev["end"], "end": nxt["start"]}
        elif prev:
            aligned[i] = {"start": prev["end"], "end": prev["end"] + 0.2}
        elif nxt:
            aligned[i] = {"start": max(0.0, nxt["start"] - 0.2), "end": nxt["start"]}
        else:
            aligned[i] = {"start": 0.0, "end": 0.2}

    return [{"text": w, "start": a["start"], "end": a["end"]} for w, a in zip(script_words, aligned)]


def get_script_aligned_words(wav_path: str, script_text: str, language: str = "en") -> list[dict]:
    """Whisper for timing, script text for display -- the function render.py should use."""
    whisper_words = get_word_timestamps(wav_path, language=language)
    return align_words_to_script(script_text, whisper_words)


def chunk_captions(words: list[dict], chunk_size: int = 3) -> list[dict]:
    """Groups words into fixed-size chunks for 3-word-at-a-time caption display."""
    chunks = []
    for i in range(0, len(words), chunk_size):
        group = words[i:i + chunk_size]
        chunks.append({
            "words": group,
            "start": group[0]["start"],
            "end": group[-1]["end"],
        })
    return chunks
