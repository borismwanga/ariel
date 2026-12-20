"""Ariel's voice (D12), with ElevenLabs: speaking (her designed voice "Ariel") and hearing (Scribe).

Speaking: the browser sends one sentence at a time as Ariel writes; the server adds the API key and
returns MP3. Hearing: the browser sends one push-to-talk recording; Scribe returns the text, with the
system's own names given as keyterms (the listening test heard "Proxmox" as "Rocksmoks" without them).
"""

import json
import urllib.error
import urllib.parse
import urllib.request
import uuid

from ariel.config import Settings, read_secret

API = "https://api.elevenlabs.io/v1/text-to-speech/{voice}"
STT_API = "https://api.elevenlabs.io/v1/speech-to-text"
STT_MODEL = "scribe_v3"
MAX_CHARS = 1000  # one request = one or two sentences; a cap so a bug can't burn the month's credits
MAX_AUDIO = 10 * 1024 * 1024  # one push-to-talk recording (about a minute is far below this)
# Names Scribe should expect: the system's own vocabulary, which no general model knows.
KEYTERMS = ["Ariel", "Uranus", "Sol", "Jupiter", "Saturn", "Mercury", "Earth", "Europa", "Ganymede", "Thebe",
            "Callisto", "Proxmox", "Docker", "Portainer", "Nginx Proxy Manager", "AdGuard", "Tailscale",
            "Home Assistant", "OrreryOS", "ElevenLabs", "Claude", "Sonnet", "Opus", "Vega"]


def key() -> str:
    k = read_secret("elevenlabs-api-key")
    if not k:
        raise VoiceError("No ElevenLabs key: run `ariel set-secret elevenlabs-api-key`.")
    return k


def call(req: urllib.request.Request, timeout: int = 60) -> bytes:
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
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


LIVE_URL = "wss://api.elevenlabs.io/v1/speech-to-text/realtime"
LIVE_MODEL = "scribe_v3_live"
LIVE_SECONDS = 900  # one conversation-mode session (the token itself expires after 15 minutes unused)


def live_session() -> dict:
    """For conversation mode: a single-use token for Scribe realtime, so the browser connects to ElevenLabs
    directly without ever holding the API key. The token is consumed on first use."""
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/single-use-token/realtime_scribe?max_session_duration_seconds={LIVE_SECONDS}",
        b"", {"xi-api-key": key()}, method="POST")
    token = json.loads(call(req, timeout=30))["token"]
    query = [("token", token), ("model_id", LIVE_MODEL), ("audio_format", "pcm_16000"),
             ("commit_strategy", "turn_prediction")] + [("keyterms", t) for t in KEYTERMS]
    return {"url": LIVE_URL + "?" + urllib.parse.urlencode(query), "sample_rate": 16000,
            "max_seconds": LIVE_SECONDS}


def hear(audio: bytes, mime: str) -> dict:
    """Text of one push-to-talk recording: {"text", "language"}. Any mix of FR/NL/EN."""
    if not audio:
        raise VoiceError("Empty recording.")
    if len(audio) > MAX_AUDIO:
        raise VoiceError("Recording too long.")
    boundary = uuid.uuid4().hex

    def field(name: str, value: str) -> bytes:
        return f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
    ext = {"audio/webm": "webm", "audio/mp4": "m4a", "audio/ogg": "ogg", "audio/wav": "wav"}.get(
        mime.split(";")[0].strip(), "webm")
    body = (field("model_id", STT_MODEL) + field("tag_audio_events", "false")
            + b"".join(field("keyterms", t) for t in KEYTERMS)
            + f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="talk.{ext}"\r\n'
              f"Content-Type: {mime.split(';')[0]}\r\n\r\n".encode() + audio + f"\r\n--{boundary}--\r\n".encode())
    req = urllib.request.Request(STT_API, body, {"xi-api-key": key(),
                                                 "Content-Type": f"multipart/form-data; boundary={boundary}"})
    data = json.loads(call(req, timeout=120))
    return {"text": data.get("text", "").strip(), "language": data.get("language_code")}


class VoiceError(RuntimeError):
    """ElevenLabs refused (no key, quota, plan): the message is shown to Boris as is."""


def speak(settings: Settings, text: str, previous: str = "") -> bytes:
    """MP3 for one piece of Ariel's reply. `previous` (the sentence before) keeps the intonation flowing."""
    body = {"text": text[:MAX_CHARS], "model_id": settings.tts_model}
    if previous:
        body["previous_text"] = previous[-MAX_CHARS:]
    req = urllib.request.Request(
        API.format(voice=settings.voice_id) + "?output_format=mp3_44100_128", json.dumps(body).encode(),
        {"xi-api-key": key(), "Content-Type": "application/json", "Accept": "audio/mpeg"})
    return call(req)
