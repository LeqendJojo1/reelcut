"""Load word-level transcripts from ElevenLabs Scribe or Whisper JSON."""
import json
from dataclasses import dataclass


@dataclass
class Word:
    text: str
    start: float
    end: float


def load_words(path):
    """Return a list of Word from a Scribe or Whisper JSON file."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return parse_words(data)


def parse_words(data):
    if "words" in data:  # ElevenLabs Scribe: {"words": [{"text", "start", "end", "type"}]}
        return [Word(w["text"].strip(), float(w["start"]), float(w["end"]))
                for w in data["words"]
                if w.get("type", "word") == "word" and w["text"].strip()]
    words = []  # Whisper with word_timestamps=True: {"segments": [{"words": [{"word", "start", "end"}]}]}
    for seg in data.get("segments", []):
        for w in seg.get("words", []):
            t = w.get("word", w.get("text", "")).strip()
            if t:
                words.append(Word(t, float(w["start"]), float(w["end"])))
    if not words and "segments" not in data:
        raise ValueError("unknown transcript format: expected Scribe 'words' or Whisper 'segments'")
    return words
