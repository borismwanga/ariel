"""The OrreryOS look: /api/ui gives the host code and default palette, public, from the environment."""

from conftest import FakeClaude, make_ariel
from fastapi.testclient import TestClient

from ariel.web.app import create_app
from ariel.web.auth import hash_password


def ui(monkeypatch, settings, store, memory, **env):
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    app = create_app(make_ariel(settings, store, memory, FakeClaude()), store, hash_password("password1"))
    return TestClient(app).get("/api/ui")


def test_defaults_without_signing_in(monkeypatch, settings, store, memory):
    monkeypatch.delenv("ARIEL_HOST_CODE", raising=False)
    monkeypatch.delenv("ARIEL_PALETTE", raising=False)
    r = ui(monkeypatch, settings, store, memory)
    assert r.status_code == 200
    assert r.json() == {"host": "0xM13", "palette": "a"}


def test_from_environment(monkeypatch, settings, store, memory):
    r = ui(monkeypatch, settings, store, memory, ARIEL_HOST_CODE="0xV101", ARIEL_PALETTE="C")
    assert r.json() == {"host": "0xV101", "palette": "c"}


def test_unknown_palette_falls_back_to_a(monkeypatch, settings, store, memory):
    assert ui(monkeypatch, settings, store, memory, ARIEL_PALETTE="z").json()["palette"] == "a"
