"""reelcut: cut the best take of every sentence out of a long phone recording.

You record every line several times, keep talking, and reelcut does the boring part:
  1. reads a word-level transcript (ElevenLabs Scribe or Whisper JSON),
  2. groups words into phrases by pauses,
  3. for sentences you said more than once, keeps the LAST complete take,
  4. cuts those windows, crops to 9:16, denoises and normalises to -14 LUFS.
"""
import argparse, json, os, re, subprocess, sys, tempfile
from difflib import SequenceMatcher

def load_words(path):
    d = json.load(open(path, encoding="utf-8"))
    if "words" in d:  # ElevenLabs Scribe
        return [dict(t=w["text"], s=w["start"], e=w["end"]) for w in d["words"] if w.get("type", "word") == "word"]
    words = []  # Whisper (word_timestamps=True)
    for seg in d.get("segments", []):
        for w in seg.get("words", []):
            words.append(dict(t=w["word"].strip(), s=w["start"], e=w["end"]))
    return words

def phrases(words, gap):
    out, cur = [], []
    for w in words:
        if cur and w["s"] - cur[-1]["e"] > gap:
            out.append(cur); cur = []
        cur.append(w)
    if cur: out.append(cur)
    return [dict(text=" ".join(w["t"] for w in p), s=p[0]["s"], e=p[-1]["e"]) for p in out]

def norm(t):
    return re.sub(r"[^\w ]", "", t.lower()).strip()

def best_takes(ph, sim, min_words):
    keep = []
    for i, p in enumerate(ph):
        if len(norm(p["text"]).split()) < min_words or p["text"].rstrip().endswith(("...", "--", "…")):
            continue
        later = any(SequenceMatcher(None, norm(p["text"]), norm(q["text"])).ratio() >= sim for q in ph[i + 1:i + 6])
        if not later:
            keep.append(p)
    return keep

def run(cmd):
    subprocess.run(cmd, check=True)

def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("video"); a.add_argument("transcript"); a.add_argument("-o", "--out", default="rough_cut.mp4")
    a.add_argument("--start", type=float, default=0); a.add_argument("--end", type=float, default=1e9)
    a.add_argument("--gap", type=float, default=0.7, help="pause in seconds that splits phrases")
    a.add_argument("--similar", type=float, default=0.6, help="how alike two takes must be to count as repeats")
    a.add_argument("--min-words", type=int, default=2)
    a.add_argument("--crop", default="ih*9/16:ih", help="ffmpeg crop w:h (default centre 9:16)")
    a.add_argument("--pad", type=float, nargs=2, default=(0.15, 0.25), metavar=("BEFORE", "AFTER"))
    a.add_argument("--plan", action="store_true", help="only print the chosen takes")
    a.add_argument("--ffmpeg", default="ffmpeg")
    o = a.parse_args(argv)
    ph = [p for p in phrases(load_words(o.transcript), o.gap) if o.start <= p["s"] <= o.end]
    keep = best_takes(ph, o.similar, o.min_words)
    for p in keep:
        print(f"{p['s']:8.2f}-{p['e']:8.2f}  {p['text']}")
    if o.plan or not keep:
        return
    vf = f"crop={o.crop},scale=1080:1920,fps=30,format=yuv420p"
    with tempfile.TemporaryDirectory() as tmp:
        parts = []
        for i, p in enumerate(keep):
            s = max(0, p["s"] - o.pad[0]); d = p["e"] + o.pad[1] - s; part = os.path.join(tmp, f"{i:03d}.mp4")
            run([o.ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{s:.2f}", "-i", o.video, "-t", f"{d:.2f}",
                 "-vf", vf, "-af", "afftdn=nf=-30,aresample=48000", "-c:v", "libx264", "-crf", "18", "-preset", "fast",
                 "-c:a", "aac", "-b:a", "192k", "-ac", "2", part])
            parts.append(part)
        lst = os.path.join(tmp, "list.txt")
        open(lst, "w").write("".join(f"file '{p}'\n" for p in parts))
        run([o.ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst,
             "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-c:v", "libx264", "-crf", "20", "-c:a", "aac", "-b:a", "192k", o.out])
    print("->", o.out)

if __name__ == "__main__":
    main()
