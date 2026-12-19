"""M1 tests: storage, prompt assembly, turn handling and passwords. No network."""

import asyncio
from dataclasses import replace

import pytest

from ariel.config import Settings
from ariel.conversation.context import load_prompt, system_blocks, turn_note
from ariel.conversation.turn import Ariel
from ariel.memory.store import Store
from ariel.router.claude import Reply
from ariel.web.auth import hash_password, verify_password

THINKING = {"type": "thinking", "thinking": "", "signature": "sig-abc"}


class FakeClaude:
    """Yields scripted deltas and a final Reply; records what it was sent."""

    def __init__(self, stop_reason="end_turn", fail=False):
        self.stop_reason, self.fail, self.calls = stop_reason, fail, []

    async def stream(self, model, effort, system, messages):
        self.calls.append({"model": model, "effort": effort, "system": system, "messages": messages})
        yield "Hel"
        if self.fail:
            raise RuntimeError("connection lost")
        yield "lo."
        content = [THINKING, {"type": "text", "text": "Hello."}]
        yield Reply(content=content, text="Hello.", model=model, stop_reason=self.stop_reason,
                    usage={"input_tokens": 10, "output_tokens": 3})


@pytest.fixture
def settings(tmp_path):
    return replace(Settings.from_env(), data_dir=tmp_path)


def run_turn(ariel, cid, text, deep=False):
    async def go():
        return [item async for item in ariel.turn(cid, text, channel="test", deep=deep)]
    return asyncio.run(go())


def test_persona_comments_are_stripped(settings):
    persona = load_prompt(settings.persona_dir / "ariel.md")
    assert persona.startswith("# Ariel")
    assert "OPEN QUESTIONS" not in persona and "<!--" not in persona


def test_system_prompt_is_stable_and_cached(settings):
    first, second = system_blocks(settings.persona_dir), system_blocks(settings.persona_dir)
    assert first == second
    assert first[-1]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in first[0]


def test_turn_note_has_weekday_and_zone():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    note = turn_note(datetime(2026, 12, 19, 21, 40, tzinfo=ZoneInfo("Europe/Brussels")), "web")
    assert note == "Boris's local time: Saturday 19 December 2026, 21:40 (CET). Channel: web."


def test_turn_is_stored_whole_and_replayed_unchanged(settings):
    store, claude = Store(settings.db_path), FakeClaude()
    ariel = Ariel(settings, store, claude)
    cid = store.current_conversation()
    items = run_turn(ariel, cid, "hi")
    assert [i for i in items if isinstance(i, str)] == ["Hel", "lo."]

    run_turn(ariel, cid, "again", deep=True)
    sent = claude.calls[1]["messages"]
    assert [m["role"] for m in sent] == ["user", "system", "assistant", "user", "system"]
    assert sent[2]["content"][0] == THINKING  # thinking block replayed byte-for-byte
    assert claude.calls[1]["model"] == settings.deep_model
    assert claude.calls[0]["model"] == settings.chat_model
    assert store.transcript(cid)[1]["text"] == "Hello."


def test_refused_turn_is_not_stored(settings):
    store = Store(settings.db_path)
    ariel = Ariel(settings, store, FakeClaude(stop_reason="refusal"))
    cid = store.current_conversation()
    run_turn(ariel, cid, "hi")
    assert store.api_messages(cid) == []


def test_failed_turn_is_not_stored(settings):
    store = Store(settings.db_path)
    ariel = Ariel(settings, store, FakeClaude(fail=True))
    cid = store.current_conversation()
    with pytest.raises(RuntimeError):
        run_turn(ariel, cid, "hi")
    assert store.api_messages(cid) == []


def test_new_conversation_becomes_current(settings):
    store = Store(settings.db_path)
    first = store.current_conversation()
    second = store.new_conversation()
    assert second != first and store.current_conversation() == second


def test_sessions(settings):
    store = Store(settings.db_path)
    token = store.new_session()
    assert store.valid_session(token)
    assert not store.valid_session("nope") and not store.valid_session(None)


def test_secrets_file(tmp_path, monkeypatch):
    import os
    from ariel.config import read_secret, write_secret
    monkeypatch.delenv("ARIEL_LOGIN_HASH", raising=False)
    path = tmp_path / "secrets.env"
    write_secret("anthropic-api-key", "sk-ant-test", path)
    write_secret("login-hash", "scrypt$x", path)
    assert read_secret("anthropic-api-key", path) == "sk-ant-test"
    assert read_secret("login-hash", path) == "scrypt$x"
    assert read_secret("missing", path) is None
    if os.name == "posix":
        assert path.stat().st_mode & 0o777 == 0o600
    monkeypatch.setenv("ARIEL_LOGIN_HASH", "from-env")
    assert read_secret("login-hash", path) == "from-env"


def test_password_hash():
    stored = hash_password("correct horse")
    assert verify_password("correct horse", stored)
    assert not verify_password("wrong horse", stored)
    assert not verify_password("x", "garbage")
