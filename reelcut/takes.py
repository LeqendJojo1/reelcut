"""Group words into phrases and pick the best take of every repeated line."""
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

# Filler words that are dropped from the start/end of a take (German + English).
# "um" is missing on purpose: it is a regular German word ("Um acht machen wir auf.").
FILLERS = {"äh", "ähm", "öh", "öhm", "hm", "hmm", "mhm", "uh", "uhm", "erm", "ehm"}


@dataclass
class Phrase:
    words: list = field(default_factory=list)

    @property
    def start(self):
        return self.words[0].start

    @property
    def end(self):
        return self.words[-1].end

    @property
    def text(self):
        return " ".join(w.text for w in self.words)


def norm(text):
    return re.sub(r"[^\w ]", "", text.lower()).strip()


def split_phrases(words, gap=0.7):
    """Start a new phrase wherever the pause between two words exceeds `gap` seconds."""
    out, cur = [], []
    for w in words:
        if cur and w.start - cur[-1].end > gap:
            out.append(Phrase(cur))
            cur = []
        cur.append(w)
    if cur:
        out.append(Phrase(cur))
    return out


def trim_fillers(phrase):
    """Remove filler words at the edges of a phrase. Returns None if nothing is left."""
    ws = list(phrase.words)
    while ws and norm(ws[0].text) in FILLERS:
        ws.pop(0)
    while ws and norm(ws[-1].text) in FILLERS:
        ws.pop()
    return Phrase(ws) if ws else None


def is_broken(phrase):
    t = phrase.text.rstrip()
    return t.endswith(("...", "--", "…", "-"))


def similarity(a, b):
    return SequenceMatcher(None, norm(a), norm(b)).ratio()


def is_repeat(a, b, similar=0.6):
    """True if phrase text `b` (said later) is another take of `a`.

    Catches full repeats, and the common case of a short false start that is
    later said in full ("Sag mal was." -> "Sag mal was, bei dem jemand widerspricht.").
    """
    na, nb = norm(a), norm(b)
    if not na or not nb:
        return False
    if SequenceMatcher(None, na, nb).ratio() >= similar:
        return True
    if len(nb) > len(na):
        head = nb[:len(na) + 3]
        return SequenceMatcher(None, na, head).ratio() >= max(similar, 0.8)
    return False


_SENT_END = (".", "!", "?")


def dedupe_sentences(phrase, similar=0.8):
    """Inside one phrase, drop a sentence that is immediately said again."""
    sents, cur = [], []
    for w in phrase.words:
        cur.append(w)
        if w.text.endswith(_SENT_END):
            sents.append(cur)
            cur = []
    if cur:
        sents.append(cur)
    if len(sents) < 2:
        return phrase
    kept = []
    for i, s in enumerate(sents):
        nxt = sents[i + 1] if i + 1 < len(sents) else None
        txt = " ".join(w.text for w in s)
        if nxt and similarity(txt, " ".join(w.text for w in nxt)) >= similar:
            continue
        kept.extend(s)
    return Phrase(kept)


def best_takes(phrases, similar=0.6, min_words=2, lookahead=5, fillers=True):
    """Keep a phrase only if none of the next `lookahead` phrases repeats it.

    People re-record a line until it sits, so the LAST version is the good one.
    Broken takes (ending in "..." or "--") and very short fragments are dropped.
    """
    if fillers:
        phrases = [p for p in (trim_fillers(p) for p in phrases) if p]
    phrases = [dedupe_sentences(p) for p in phrases]
    keep = []
    for i, p in enumerate(phrases):
        if len(norm(p.text).split()) < min_words or is_broken(p):
            continue
        later = phrases[i + 1:i + 1 + lookahead]
        if not any(is_repeat(p.text, q.text, similar) for q in later):
            keep.append(p)
    return keep


@dataclass
class Clip:
    """A window of the source video, and where it lands on the output timeline."""
    src_start: float
    src_end: float
    out_start: float
    phrase: Phrase

    @property
    def duration(self):
        return self.src_end - self.src_start


def build_clips(phrases, pad=(0.15, 0.25)):
    """Turn phrases into padded, non-overlapping clips laid end to end."""
    clips, t = [], 0.0
    prev_end = 0.0
    for p in phrases:
        s = max(prev_end, p.start - pad[0], 0.0)
        e = p.end + pad[1]
        if e <= s:
            continue
        clips.append(Clip(s, e, t, p))
        t += e - s
        prev_end = e
    return clips
