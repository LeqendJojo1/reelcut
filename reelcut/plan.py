"""Save the chosen takes as an editable JSON plan, and load it back.

Workflow: `reelcut plan` writes plan.json -> you delete or reorder takes by hand ->
`reelcut cut --plan-file plan.json` renders exactly that.
"""
import json

from .takes import Phrase, build_clips
from .transcript import Word


def dump_plan(phrases, path, video=None):
    data = {
        "video": video,
        "takes": [{"start": round(p.start, 3), "end": round(p.end, 3), "text": p.text,
                   "words": [[w.text, round(w.start, 3), round(w.end, 3)] for w in p.words]}
                  for p in phrases],
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_plan(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    phrases = []
    for t in data["takes"]:
        words = [Word(*w) for w in t.get("words", [])] or [Word(t["text"], t["start"], t["end"])]
        phrases.append(Phrase(words))
    return data.get("video"), phrases


def clips_from_plan(path, pad=(0.15, 0.25)):
    video, phrases = load_plan(path)
    return video, build_clips(phrases, pad)
