# reelcut

[![test](https://github.com/LeqendJojo1/reelcut/actions/workflows/test.yml/badge.svg)](https://github.com/LeqendJojo1/reelcut/actions/workflows/test.yml)

Film a short-form video like a normal person: phone on a tripod, say every line until it sits, keep talking.
`reelcut` finds the **last good take of each sentence** and gives you a clean 9:16 rough cut with word captions, ready for TikTok, Reels and Shorts (or for polishing in CapCut).

No GUI, no account, no upload of your footage. Pure Python standard library + `ffmpeg`.

## Install

```
pip install git+https://github.com/LeqendJojo1/reelcut
```

You need [`ffmpeg`](https://ffmpeg.org) on your PATH.

## Use

```bash
# 1. word-level transcript (ElevenLabs Scribe; or bring your own Whisper JSON)
export ELEVENLABS_API_KEY=...
reelcut transcribe HANDY.mp4 --language deu          # -> HANDY.json

# 2. see which takes reelcut keeps
reelcut plan HANDY.json --start 500 --end 700

# 3. render: 1080x1920, denoised, -14 LUFS, captions burned in, .srt next to it
reelcut cut HANDY.mp4 HANDY.json --start 500 --end 700 --captions -o cut.mp4
```

### Edit the plan by hand

```bash
reelcut plan HANDY.json --video HANDY.mp4 --save plan.json   # delete/reorder takes in plan.json
reelcut cut --plan-file plan.json -o cut.mp4
```

### A whole shooting day

```bash
reelcut batch ./footage -o ./cuts --captions   # every clip with a same-named .json transcript
```

### Straight into CapCut

Close CapCut, then:

```bash
reelcut capcut take.mp4 take.json --name "Monday video"
```

reelcut clones one of your own CapCut projects as a template (the newest one with a
video clip, or `--template NAME`), drops its old clips, texts and looks, and lays every
kept take on the timeline with real CapCut keyframe moves (`--motion`):

| `--motion` | what you get |
|---|---|
| `mix` (default) | slow eased push-ins, punch-ins, pull-outs and drifts in turn, plus a quick 0.5 s zoom on questions and numbers |
| `push` | a slow push-in on every clip (`--zoom 1.08`) |
| `snap` | the quick 0.5 s zoom on every clip |
| `punch` | static punch-in on every other cut (`--punch 1.12`) |
| `none` | no moves |

The keyframes use CapCut's own "smooth in and out" curve, so you can tweak every move in CapCut. Open CapCut and do the fine cut there. An `.srt` lands next to the
video for CapCut's subtitle import. reelcut refuses to write while CapCut is running,
because CapCut rewrites the project when it quits.

### Long-form (16:9)

`--landscape` works for `cut`, `batch` and `capcut` and gives you 1920x1080 for YouTube.

## How it picks takes

1. Words are grouped into phrases wherever you pause longer than `--gap` (0.7 s).
2. Filler words at the edges (`äh`, `ähm`, `uh`, `uhm` …) are trimmed (`--keep-fillers` to keep them).
3. A sentence you say twice in one breath keeps only the second version.
4. A phrase is dropped if one of the next five phrases is another take of it: either similar text (`--similar`, 0.6) or the same start said in full (`"Sag mal was."` → `"Sag mal was, bei dem jemand widerspricht."`).
5. Broken takes ending in `...` or `--` and one-word fragments are dropped.

Clips get a little padding (`--pad 0.15 0.25`), never overlap, and captions are re-timed to the cut.

| Option | Default | |
|---|---|---|
| `--crop` | `ih*9/16:ih` | any ffmpeg crop, e.g. `608:1080:700:0` to frame off-centre |
| `--lufs` | `-14` | loudness target |
| `--no-denoise` | off | skip `afftdn` |
| `--captions` | off | burn in word-highlight captions |
| `--no-srt` | off | don't write the `.srt` |

## Development

```
pip install -e ".[test]"
pytest
```

Built for [Reelfabrik](https://reelfabrik.de), short videos for local businesses in Potsdam. MIT licence.
