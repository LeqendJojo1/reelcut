# Changelog

## 0.4.1
- Package metadata and a publish workflow for PyPI (not on PyPI yet)
- Fix: `reelcut capcut` zoomed landscape footage in too far in 9:16 projects
- Fix: "um" is no longer trimmed as a filler, because it is a regular German word

## 0.4.0
- `--motion` for `reelcut capcut`: real keyframe camera moves (eased push-ins, pull-outs, drifts, quick 0.5 s zooms on questions and numbers, punch-ins)

## 0.3.0
- `reelcut capcut`: writes the cut straight into a new CapCut desktop project, cloned from one of your own projects, with punch-ins on every other cut
- `--landscape` for 16:9 long-form (render, batch and CapCut)
- refuses to touch CapCut projects while CapCut is open; keeps a backup of the project index

## 0.2.0
- Subcommands: `plan`, `cut`, `batch`, `transcribe`
- Word-highlight captions burned into the video (`--captions`) and an `.srt` next to every cut
- Editable JSON plans (`plan --save`, `cut --plan-file`)
- Batch mode for a whole folder of clips
- `transcribe` via ElevenLabs Scribe, standard library only
- Smarter take picking: filler trimming, false starts, sentences repeated in one breath
- Clips never overlap; captions follow the cut timeline
- Tests + GitHub Actions CI

## 0.1.0
- First version: best-take rough cut from a Scribe/Whisper transcript
