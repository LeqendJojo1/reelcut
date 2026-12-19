"""End-to-end render with a synthetic video. Skipped when ffmpeg is missing."""
import shutil
import subprocess

import pytest

from reelcut.cli import main

ffmpeg = shutil.which("ffmpeg")
pytestmark = pytest.mark.skipif(not ffmpeg, reason="ffmpeg not installed")


def probe_duration(path):
    out = subprocess.run([ffmpeg, "-i", str(path)], capture_output=True, text=True).stderr
    h, m, s = out.split("Duration: ")[1].split(",")[0].split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def test_cut_end_to_end(tmp_path):
    import os
    src = tmp_path / "in.mp4"
    subprocess.run([ffmpeg, "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1920x1080:d=8",
                    "-f", "lavfi", "-i", "sine=f=440:d=8", "-shortest", "-c:v", "libx264", "-c:a", "aac", str(src)], check=True)
    sample = os.path.join(os.path.dirname(__file__), "..", "examples", "sample_scribe.json")
    out = tmp_path / "cut.mp4"
    main(["cut", str(src), sample, "-o", str(out), "--captions"])
    assert out.exists() and (tmp_path / "cut.srt").exists()
    # two takes: 2.05-3.55 and 4.55-6.95 -> about 3.9s
    assert 3.5 < probe_duration(out) < 4.4
