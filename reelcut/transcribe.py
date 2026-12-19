"""Optional: get a word-level transcript from ElevenLabs Scribe (needs ELEVENLABS_API_KEY).

Uses only the standard library. The audio is extracted to a small mono file first,
so long phone videos upload fast. Billing is per audio minute on your ElevenLabs plan.
"""
import json
import os
import subprocess
import tempfile
import urllib.request
import uuid

API_URL = "https://api.elevenlabs.io/v1/speech-to-text"


def _multipart(fields, file_field, filename, payload):
    boundary = uuid.uuid4().hex
    body = b""
    for k, v in fields.items():
        body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n").encode()
    body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{file_field}\"; filename=\"{filename}\"\r\n"
             "Content-Type: audio/mpeg\r\n\r\n").encode() + payload + f"\r\n--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"


def transcribe(video, out_json, language=None, ffmpeg="ffmpeg", model="scribe_v1", api_key=None):
    key = api_key or os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        raise SystemExit("Set ELEVENLABS_API_KEY (or transcribe with Whisper and pass its JSON instead).")
    with tempfile.TemporaryDirectory() as tmp:
        mp3 = os.path.join(tmp, "audio.mp3")
        subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", video,
                        "-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k", mp3], check=True)
        with open(mp3, "rb") as f:
            audio = f.read()
    fields = {"model_id": model, "timestamps_granularity": "word", "tag_audio_events": "false"}
    if language:
        fields["language_code"] = language
    body, ctype = _multipart(fields, "file", "audio.mp3", audio)
    req = urllib.request.Request(API_URL, data=body, method="POST",
                                 headers={"xi-api-key": key, "Content-Type": ctype})
    with urllib.request.urlopen(req, timeout=600) as r:
        data = json.load(r)
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    return out_json
