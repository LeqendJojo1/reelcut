"""Captions on the OUTPUT timeline: SRT files and word-by-word ASS for burn-in."""


def _out_words(clips):
    """Yield (text, start, end) for every word, shifted onto the cut timeline."""
    for c in clips:
        off = c.out_start - c.src_start
        for w in c.phrase.words:
            s = max(w.start, c.src_start) + off
            e = min(w.end, c.src_end) + off
            if e > s:
                yield w.text, s, e


def chunk_words(clips, max_words=3, max_chars=18):
    """Group words into short caption chunks (social-video style)."""
    chunks, cur = [], []
    for text, s, e in _out_words(clips):
        chars = sum(len(t) + 1 for t, _, _ in cur) + len(text)
        if cur and (len(cur) >= max_words or chars > max_chars or s - cur[-1][2] > 0.4):
            chunks.append(cur)
            cur = []
        cur.append((text, s, e))
    if cur:
        chunks.append(cur)
    return chunks


def _ts_srt(t):
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def to_srt(clips, max_words=3, max_chars=18):
    lines = []
    for i, ch in enumerate(chunk_words(clips, max_words, max_chars), 1):
        text = " ".join(t for t, _, _ in ch)
        lines.append(f"{i}\n{_ts_srt(ch[0][1])} --> {_ts_srt(ch[-1][2])}\n{text}\n")
    return "\n".join(lines)


def _ts_ass(t):
    cs = int(round(t * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Reel,{font},{size},&H00FFFFFF,&H0000E5FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,6,2,2,60,60,{margin},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def _esc(t):
    return t.replace("\\", "\\\\").replace("{", "(").replace("}", ")")


def to_ass(clips, font="Arial", size=78, margin=520, highlight="&H0000E5FF&", upper=True, w=1080, h=1920):
    """Word-highlight captions: the spoken word lights up in `highlight` (ASS BGR colour)."""
    out = [ASS_HEADER.format(font=font, size=size, margin=margin, w=w, h=h)]
    for ch in chunk_words(clips):
        words = [(t.upper() if upper else t) for t, _, _ in ch]
        for k, (_, s, e) in enumerate(ch):
            end = ch[k + 1][1] if k + 1 < len(ch) else e
            parts = [(f"{{\\c{highlight}}}{_esc(w)}{{\\c&H00FFFFFF&}}" if j == k else _esc(w))
                     for j, w in enumerate(words)]
            out.append(f"Dialogue: 0,{_ts_ass(s)},{_ts_ass(end)},Reel,,0,0,0,,{' '.join(parts)}")
    return "\n".join(out) + "\n"
