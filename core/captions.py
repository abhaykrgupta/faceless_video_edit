"""Word-level timestamps via faster-whisper, chunked into 3-word caption groups."""
from faster_whisper import WhisperModel

MODEL_SIZE = "small"
_model = None


def get_whisper():
    global _model
    if _model is None:
        _model = WhisperModel(MODEL_SIZE, device="cpu", compute_type="int8")
    return _model


def get_word_timestamps(wav_path: str, language: str = "en") -> list[dict]:
    """Returns [{text, start, end}] in seconds, relative to the scene wav."""
    model = get_whisper()
    segments, _ = model.transcribe(wav_path, language=language, word_timestamps=True)
    words = []
    for seg in segments:
        for w in seg.words:
            text = w.word.strip()
            if text:
                words.append({"text": text, "start": w.start, "end": w.end})
    return words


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
