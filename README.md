# reelcut

Film a short-form video like a normal person: phone on a tripod, say every line until it sits, keep talking.
`reelcut` finds the last good take of each sentence and gives you a clean 9:16 rough cut, ready for CapCut.

```
pip install git+https://github.com/LeqendJojo1/reelcut
reelcut HANDY.mp4 transcript.json --start 500 --end 700 --plan   # see which takes it keeps
reelcut HANDY.mp4 transcript.json --start 500 --end 700 -o cut.mp4
```

- Transcript: ElevenLabs Scribe JSON or Whisper JSON with word timestamps
- Keeps the **last** complete version of repeated sentences, drops broken ones ("…", "--")
- Crops to 1080×1920, light denoise, loudness -14 LUFS (TikTok/Reels/Shorts)
- Needs `ffmpeg` on your PATH

Built for [Reelfabrik](https://reelfabrik.de), short videos for local businesses in Potsdam.

MIT licence.
