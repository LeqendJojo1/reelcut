# Changelog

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
