"""Ariel's voice (D12): text to speech with ElevenLabs, her designed voice "Ariel".

The browser sends one sentence at a time as Ariel writes; the server adds the API key and returns MP3.
Hearing (speech to text, ElevenLabs Scribe) comes later, on new hardware.
"""

import json
import urllib.error
import urllib.request

from ariel.config import Settings, read_secret

API = "https://api.elevenlabs.io/v1/text-to-speech/{voice}"
MAX_CHARS = 1000  # one request = one or two sentences; a cap so a bug can't burn the month's credits


class VoiceError(RuntimeError):
    """ElevenLabs refused (no key, quota, plan): the message is shown to Boris as is."""


def speak(settings: Settings, text: str, previous: str = "") -> bytes:
    """MP3 for one piece of Ariel's reply. `previous` (the sentence before) keeps the intonation flowing."""
    key = read_secret("elevenlabs-api-key")
    if not key:
        raise VoiceError("No ElevenLabs key: run `ariel set-secret elevenlabs-api-key`.")
    body = {"text": text[:MAX_CHARS], "model_id": settings.tts_model}
    if previous:
        body["previous_text"] = previous[-MAX_CHARS:]
    req = urllib.request.Request(
        API.format(voice=settings.voice_id) + "?output_format=mp3_44100_128", json.dumps(body).encode(),
        {"xi-api-key": key, "Content-Type": "application/json", "Accept": "audio/mpeg"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read())["detail"]
            message = detail.get("message", str(detail)) if isinstance(detail, dict) else str(detail)
        except Exception:
            message = f"HTTP {e.code}"
        raise VoiceError(f"ElevenLabs: {message}") from None
    except OSError as e:
        raise VoiceError(f"ElevenLabs unreachable: {e}") from None
