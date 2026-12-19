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
           burn_captions=False, caption_opts=None, crf=20):
    """Render clips of `video` into one 1080x1920 file at `out`."""
    if not clips:
        raise ValueError("nothing to render")
    vf = f"crop={crop},scale=1080:1920,fps=30,format=yuv420p"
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
                f.write(to_ass(clips, **(caption_opts or {})))
            post_vf = ["-vf", f"ass='{_ass_filter_path(ass)}'"]
        _run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst,
              *post_vf, "-af", f"loudnorm=I={lufs}:TP=-1.5:LRA=11",
              "-c:v", "libx264", "-crf", str(crf), "-preset", "medium",
              "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out])
    return out
