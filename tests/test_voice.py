"""Ariel's voice endpoint: signed in only, the ElevenLabs key stays on the server, refusals come back clearly."""

import pytest
from conftest import FakeClaude, make_ariel
from fastapi.testclient import TestClient

from ariel.voice import VoiceError
from ariel.web import app as web
from ariel.web.auth import hash_password


@pytest.fixture
def client(settings, store, memory, monkeypatch):
    calls = []

    def fake_tts(s, text, previous=""):
        if text == "fail":
            raise VoiceError("ElevenLabs: quota exceeded")
        calls.append((s.voice_id, s.tts_model, text, previous))
        return b"ID3fake-mp3"
    monkeypatch.setattr(web, "tts", fake_tts)

    def fake_stt(audio, mime):
        if audio == b"bad":
            raise VoiceError("ElevenLabs: unsupported audio")
        calls.append(("hear", len(audio), mime))
        return {"text": "Réfléchis bien : je change de job ?", "language": "fra"}
    monkeypatch.setattr(web, "stt", fake_stt)
    c = TestClient(web.create_app(make_ariel(settings, store, memory, FakeClaude()), store, hash_password("password1")))
    c.calls = calls
    return c


def test_speak_needs_login(client):
    assert client.post("/api/speak", json={"text": "Hello."}).status_code == 401


def test_speak_returns_mp3_with_her_voice(client):
    client.post("/api/login", json={"password": "password1"})
    r = client.post("/api/speak", json={"text": "Hello, Boris.", "previous": "Hm."})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg" and r.content == b"ID3fake-mp3"
    voice_id, model, text, previous = client.calls[0]
    assert voice_id == "zQzu7e27FKnjFswCra71" and model == "eleven_v4_turbo"
    assert (text, previous) == ("Hello, Boris.", "Hm.")
    assert "xi-api-key" not in r.headers and b"sk_" not in r.content


def test_speak_errors_are_explained(client):
    client.post("/api/login", json={"password": "password1"})
    r = client.post("/api/speak", json={"text": "fail"})
    assert r.status_code == 502 and "quota" in r.json()["detail"]
    assert client.post("/api/speak", json={"text": "   "}).status_code == 422


def test_voice_page_is_served(client):
    r = client.get("/voice")
    assert r.status_code == 200 and "ArielOrb" in r.text and "ears.js" in r.text


def test_live_session_gives_a_token_url_not_the_key(client, monkeypatch):
    monkeypatch.setattr(web, "live_session", lambda: {
        "url": "wss://api.elevenlabs.io/v1/speech-to-text/realtime?token=sutkn_x&model_id=scribe_v3_live",
        "sample_rate": 16000, "max_seconds": 900})
    assert client.post("/api/hear/live").status_code == 401
    client.post("/api/login", json={"password": "password1"})
    r = client.post("/api/hear/live").json()
    assert "token=sutkn_" in r["url"] and "xi-api-key" not in r["url"] and r["sample_rate"] == 16000


def test_hear_needs_login_and_returns_text(client):
    audio = b"\x1aE\xdf\xa3fake-webm"
    assert client.post("/api/hear", content=audio, headers={"Content-Type": "audio/webm"}).status_code == 401
    client.post("/api/login", json={"password": "password1"})
    r = client.post("/api/hear", content=audio, headers={"Content-Type": "audio/webm;codecs=opus"})
    assert r.json() == {"text": "Réfléchis bien : je change de job ?", "language": "fra"}
    assert client.calls[-1] == ("hear", len(audio), "audio/webm;codecs=opus")
    bad = client.post("/api/hear", content=b"bad", headers={"Content-Type": "audio/webm"})
    assert bad.status_code == 502 and "unsupported" in bad.json()["detail"]
    too_big = client.post("/api/hear", content=b"x", headers={"Content-Type": "audio/webm",
                                                              "Content-Length": str(11 * 1024 * 1024)})
    assert too_big.status_code in (400, 413)
