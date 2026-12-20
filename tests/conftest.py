"""Shared test doubles: no network, no Ollama. Vector search uses the real sqlite-vec."""

import hashlib
import math
from dataclasses import replace

import pytest

from ariel.config import Settings
from ariel.conversation.turn import Ariel
from ariel.memory.embed import DIMENSIONS
from ariel.memory.memories import Memory
from ariel.memory.store import Store
from ariel.router.claude import Reply
from ariel.router.effort import EffortClassifier

THINKING = {"type": "thinking", "thinking": "", "signature": "sig-abc"}


class FakeEmbedder:
    """Bag-of-words hashed into a unit vector: texts sharing words are close."""

    def embed(self, texts):
        out = []
        for text in texts:
            v = [0.0] * DIMENSIONS
            for word in text.lower().replace("|", " ").replace(":", " ").split():
                v[int(hashlib.md5(word.encode()).hexdigest(), 16) % DIMENSIONS] += 1
            norm = math.sqrt(sum(x * x for x in v)) or 1
            out.append([x / norm for x in v])
        return out

    def document(self, text):
        return self.embed([text])[0]

    def query(self, text):
        return self.embed([text])[0]

    def classify(self, texts):
        return self.embed(texts)


class FakeClaude:
    """Plays scripted replies, one per call; records what it was sent.

    A script entry is a list of content blocks; a block {"type": "tool_use", ...} makes the reply stop
    for tool use. An entry {"content": [...], "stop_reason": "pause_turn"} sets the stop reason.
    """

    def __init__(self, script=None, stop_reason="end_turn", fail=False):
        self.script = list(script or [[THINKING, {"type": "text", "text": "Hello."}]])
        self.stop_reason, self.fail, self.calls = stop_reason, fail, []

    async def stream(self, model, effort, system, messages, tools=None):
        self.calls.append({"model": model, "effort": effort, "system": system,
                           "messages": messages, "tools": tools})
        entry = self.script.pop(0) if self.script else [{"type": "text", "text": "Done."}]
        content, forced = (entry["content"], entry["stop_reason"]) if isinstance(entry, dict) else (entry, None)
        text = "".join(b.get("text", "") for b in content if b["type"] == "text")
        if text:
            yield text[:3]
        if self.fail:
            raise RuntimeError("connection lost")
        if text[3:]:
            yield text[3:]
        uses_tool = any(b["type"] == "tool_use" for b in content)
        yield Reply(content=content, text=text, model=model,
                    stop_reason=forced or ("tool_use" if uses_tool else self.stop_reason),
                    usage={"input_tokens": 10, "output_tokens": 3})


@pytest.fixture
def settings(tmp_path):
    return replace(Settings.from_env(), data_dir=tmp_path)


@pytest.fixture
def store(settings):
    return Store(settings.db_path)


@pytest.fixture
def memory(store):
    return Memory(store.db, FakeEmbedder(), vector=store.vector)


def make_ariel(settings, store, memory, claude):
    return Ariel(settings, store, claude, memory, EffortClassifier(FakeEmbedder()))
