"""reelcut: cut the best take of every sentence out of a long phone recording.

You record every line several times and keep talking. reelcut reads a word-level
transcript, keeps the LAST complete take of each repeated line, and renders a clean
1080x1920 rough cut with denoise, -14 LUFS loudness and optional word captions.

commands:
  plan        show (and optionally save) the takes reelcut would keep
  cut         render a rough cut (+ SRT captions, optional burned-in captions)
  batch       cut every video in a folder that has a transcript next to it
  capcut      write the cut straight into a new CapCut desktop project (CapCut must be closed)
  transcribe  get a word transcript from ElevenLabs Scribe (needs ELEVENLABS_API_KEY)
"""
import argparse
import glob
import os
import sys

from . import __version__
from .captions import to_srt
from .plan import clips_from_plan, dump_plan
from .takes import best_takes, build_clips, split_phrases
from .transcript import load_words


def _add_take_opts(p):
    p.add_argument("--start", type=float, default=0, help="only use the recording from this second")
    p.add_argument("--end", type=float, default=float("inf"), help="... up to this second")
    p.add_argument("--gap", type=float, default=0.7, help="pause (s) that splits phrases [0.7]")
    p.add_argument("--similar", type=float, default=0.6, help="0-1, how alike two takes must be to count as a repeat [0.6]")
    p.add_argument("--min-words", type=int, default=2, help="drop shorter fragments [2]")
    p.add_argument("--keep-fillers", action="store_true", help="don't trim äh/ähm/uh at take edges")


def _add_render_opts(p):
    p.add_argument("--pad", type=float, nargs=2, default=(0.15, 0.25), metavar=("BEFORE", "AFTER"))
    p.add_argument("--crop", help="ffmpeg crop w:h[:x:y] (default: centre 9:16, or 16:9 with --landscape)")
    p.add_argument("--landscape", action="store_true", help="1920x1080 for YouTube long-form instead of 9:16")
    p.add_argument("--lufs", type=float, default=-14.0, help="target loudness [-14]")
    p.add_argument("--no-denoise", action="store_true")
    p.add_argument("--captions", action="store_true", help="burn word-highlight captions into the video")
    p.add_argument("--no-srt", action="store_true", help="don't write an .srt next to the output")
    p.add_argument("--ffmpeg", default="ffmpeg")


def choose(transcript, o):
    ph = [p for p in split_phrases(load_words(transcript), o.gap) if o.start <= p.start <= o.end]
    return best_takes(ph, o.similar, o.min_words, fillers=not o.keep_fillers)


def print_takes(takes):
    total = 0.0
    for p in takes:
        print(f"{p.start:8.2f}-{p.end:8.2f}  {p.text}")
        total += p.end - p.start
    print(f"-- {len(takes)} takes, ~{total:.1f}s", file=sys.stderr)


def do_render(video, clips, out, o):
    from .render import find_ffmpeg, render
    ff = find_ffmpeg(o.ffmpeg)
    from .render import LANDSCAPE_CROP
    size = (1920, 1080) if o.landscape else (1080, 1920)
    crop = o.crop or (LANDSCAPE_CROP if o.landscape else "ih*9/16:ih")
    render(video, clips, out, ffmpeg=ff, crop=crop, denoise=not o.no_denoise, lufs=o.lufs,
           burn_captions=o.captions, size=size)
    if not o.no_srt:
        with open(os.path.splitext(out)[0] + ".srt", "w", encoding="utf-8") as f:
            f.write(to_srt(clips))
    print("->", out)


def cmd_plan(o):
    takes = choose(o.transcript, o)
    print_takes(takes)
    if o.save:
        dump_plan(takes, o.save, video=o.video)
        print("plan saved:", o.save, file=sys.stderr)


def resolve_clips(o):
    if o.plan_file:
        video, clips = clips_from_plan(o.plan_file, tuple(o.pad))
        video = o.video or video
        if not video:
            raise SystemExit("plan has no video path - pass the video as first argument")
    else:
        if not (o.video and o.transcript):
            raise SystemExit("cut needs VIDEO TRANSCRIPT or --plan-file")
        video = o.video
        takes = choose(o.transcript, o)
        print_takes(takes)
        clips = build_clips(takes, tuple(o.pad))
    if not clips:
        raise SystemExit("no takes found - try a lower --similar or --gap")
    return video, clips


def cmd_cut(o):
    video, clips = resolve_clips(o)
    do_render(video, clips, o.out, o)


def cmd_capcut(o):
    from .capcut import write_project
    from .render import find_ffmpeg, probe
    video, clips = resolve_clips(o)
    video = os.path.abspath(video)
    w, h, dur = probe(video, find_ffmpeg(o.ffprobe))
    canvas = (1920, 1080) if o.landscape else (1080, 1920)
    name = o.name or os.path.splitext(os.path.basename(video))[0] + " reelcut"
    proj = write_project(video, clips, name, w, h, dur, root=o.capcut_root, template=o.template,
                         canvas=canvas, punch=o.punch, style=o.motion, zoom=o.zoom)
    if not o.no_srt:
        srt = os.path.splitext(video)[0] + ".reelcut.srt"
        with open(srt, "w", encoding="utf-8") as f:
            f.write(to_srt(clips))
        print("captions:", srt, "(CapCut: Text > Untertitel importieren)", file=sys.stderr)
    print(f"CapCut project '{os.path.basename(proj)}' -> {proj}")
    print("open CapCut - the cut is on the timeline.", file=sys.stderr)


def find_transcript(video):
    base = os.path.splitext(video)[0]
    for cand in (base + ".json", base + ".scribe.json", base + ".whisper.json"):
        if os.path.exists(cand):
            return cand
    return None


def list_videos(folder):
    exts = {".mp4", ".mov", ".m4v", ".mkv"}
    return sorted(os.path.join(folder, f) for f in os.listdir(folder)
                  if os.path.splitext(f)[1].lower() in exts)


def cmd_batch(o):
    os.makedirs(o.out_dir, exist_ok=True)
    done = 0
    for v in list_videos(o.folder):
        tr = find_transcript(v)
        if not tr:
            print("skip (no transcript):", v, file=sys.stderr)
            continue
        takes = choose(tr, o)
        if not takes:
            print("skip (no takes):", v, file=sys.stderr)
            continue
        out = os.path.join(o.out_dir, os.path.splitext(os.path.basename(v))[0] + "_cut.mp4")
        do_render(v, build_clips(takes, tuple(o.pad)), out, o)
        done += 1
    print(f"{done} video(s) cut", file=sys.stderr)


def cmd_transcribe(o):
    from .transcribe import transcribe
    out = o.out or os.path.splitext(o.video)[0] + ".json"
    transcribe(o.video, out, language=o.language, ffmpeg=o.ffmpeg)
    print("->", out)


def build_parser():
    a = argparse.ArgumentParser(prog="reelcut", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--version", action="version", version=f"reelcut {__version__}")
    sub = a.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("plan", help="show the takes reelcut would keep")
    p.add_argument("transcript")
    p.add_argument("--video", help="store this video path in the saved plan")
    p.add_argument("--save", metavar="PLAN.json", help="write an editable plan file")
    _add_take_opts(p)
    p.set_defaults(func=cmd_plan)

    p = sub.add_parser("cut", help="render a rough cut")
    p.add_argument("video", nargs="?")
    p.add_argument("transcript", nargs="?")
    p.add_argument("-o", "--out", default="rough_cut.mp4")
    p.add_argument("--plan-file", help="render an (edited) plan from `reelcut plan --save`")
    _add_take_opts(p)
    _add_render_opts(p)
    p.set_defaults(func=cmd_cut)

    p = sub.add_parser("batch", help="cut every video in a folder (transcript: same name .json)")
    p.add_argument("folder")
    p.add_argument("-o", "--out-dir", default="cuts")
    _add_take_opts(p)
    _add_render_opts(p)
    p.set_defaults(func=cmd_batch)

    p = sub.add_parser("capcut", help="write the cut into a new CapCut project (close CapCut first)")
    p.add_argument("video", nargs="?")
    p.add_argument("transcript", nargs="?")
    p.add_argument("--plan-file", help="use an (edited) plan from `reelcut plan --save`")
    p.add_argument("-n", "--name", help="project name (default: '<video> reelcut')")
    p.add_argument("--template", help="CapCut project to clone (default: newest one with a video clip)")
    p.add_argument("--capcut-root", help="CapCut projects folder (default: the standard location)")
    p.add_argument("--landscape", action="store_true", help="16:9 canvas for YouTube long-form")
    p.add_argument("--motion", choices=("mix", "push", "punch", "snap", "none"), default="mix",
                   help="camera moves: mix = slow push-ins, pull-outs, punch-ins, drifts and a quick 0.5 s "
                        "zoom on questions/numbers (default); push = slow push-in on every clip; punch = "
                        "static punch-in on every other cut; snap = quick zoom on every clip; none")
    p.add_argument("--zoom", type=float, default=1.08, help="how far slow push-ins go [1.08]")
    p.add_argument("--punch", type=float, default=1.12, help="size of punch-ins [1.12]")
    p.add_argument("--pad", type=float, nargs=2, default=(0.15, 0.25), metavar=("BEFORE", "AFTER"))
    p.add_argument("--no-srt", action="store_true", help="don't write an .srt next to the video")
    p.add_argument("--ffprobe", default="ffprobe")
    _add_take_opts(p)
    p.set_defaults(func=cmd_capcut)

    p = sub.add_parser("transcribe", help="word transcript via ElevenLabs Scribe")
    p.add_argument("video")
    p.add_argument("-o", "--out")
    p.add_argument("--language", help="e.g. deu, eng (default: auto)")
    p.add_argument("--ffmpeg", default="ffmpeg")
    p.set_defaults(func=cmd_transcribe)
    return a


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    o = build_parser().parse_args(argv)
    o.func(o)


if __name__ == "__main__":
    main()
