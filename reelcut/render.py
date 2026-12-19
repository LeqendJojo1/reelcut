"""ffmpeg rendering: cut clips, crop to 9:16, denoise, loudness, optional burned-in captions."""
import os
import shutil
import subprocess
import tempfile

from .captions import to_ass


def find_ffmpeg(name="ffmpeg"):
    path = shutil.which(name)
    if not path:
        raise SystemExit("ffmpeg not found. Install it (https://ffmpeg.org) or pass --ffmpeg PATH.")
    return path


def _run(cmd):
    subprocess.run(cmd, check=True)


def _ass_filter_path(path):
    # ffmpeg filter args need ':' and '\' escaped (Windows drive letters).
    return path.replace("\\", "/").replace(":", "\\:")


def render(video, clips, out, ffmpeg="ffmpeg", crop="ih*9/16:ih", denoise=True, lufs=-14.0,
           burn_captions=False, caption_opts=None, crf=20, size=(1080, 1920)):
    """Render clips of `video` into one file at `out` (1080x1920 by default, 1920x1080 for landscape)."""
    if not clips:
        raise ValueError("nothing to render")
    vf = f"crop={crop},scale={size[0]}:{size[1]},fps=30,format=yuv420p"
    af = "afftdn=nf=-30,aresample=48000" if denoise else "aresample=48000"
    with tempfile.TemporaryDirectory() as tmp:
        parts = []
        for i, c in enumerate(clips):
            part = os.path.join(tmp, f"{i:04d}.mp4")
            _run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                  "-ss", f"{c.src_start:.3f}", "-i", video, "-t", f"{c.duration:.3f}",
                  "-vf", vf, "-af", af, "-c:v", "libx264", "-crf", "16", "-preset", "fast",
                  "-c:a", "aac", "-b:a", "192k", "-ac", "2", part])
            parts.append(part)
        lst = os.path.join(tmp, "list.txt")
        with open(lst, "w", encoding="utf-8") as f:
            f.writelines(f"file '{p.replace(os.sep, '/')}'\n" for p in parts)
        post_vf = []
        if burn_captions:
            ass = os.path.join(tmp, "captions.ass")
            with open(ass, "w", encoding="utf-8") as f:
                opts = dict(caption_opts or {})
                if size[0] > size[1]:  # landscape: smaller text, lower
                    opts.setdefault("size", 64)
                    opts.setdefault("margin", 90)
                f.write(to_ass(clips, w=size[0], h=size[1], **opts))
            post_vf = ["-vf", f"ass='{_ass_filter_path(ass)}'"]
        _run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst,
              *post_vf, "-af", f"loudnorm=I={lufs}:TP=-1.5:LRA=11",
              "-c:v", "libx264", "-crf", str(crf), "-preset", "medium",
              "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out])
    return out


LANDSCAPE_CROP = "min(iw\\,ih*16/9):min(ih\\,iw*9/16)"


def probe(video, ffprobe="ffprobe"):
    """(width, height, duration_s) of the first video stream, rotation applied."""
    out = subprocess.run([ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height:stream_side_data=rotation:format=duration",
                          "-of", "json", video], capture_output=True, text=True, check=True).stdout
    import json
    j = json.loads(out)
    st = j["streams"][0]
    w, h = int(st["width"]), int(st["height"])
    rot = 0
    for sd in st.get("side_data_list", []) or []:
        rot = int(sd.get("rotation", 0) or 0)
    if abs(rot) in (90, 270):
        w, h = h, w
    return w, h, float(j["format"]["duration"])
