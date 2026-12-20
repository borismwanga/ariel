"""M3 tests: memory lifecycle, the reflection policy, reflection in a turn, and the inspector API."""

import asyncio
from datetime import datetime

import pytest
from conftest import FakeClaude, make_ariel

from ariel.memory.reflection import Reflector, decide


def op(**kw):
    base = {"op": "create", "content": "Boris plays the cello.", "kind": "semantic", "stability": "stable",
            "sensitivity": "normal", "tags": [], "replaces": None, "explicit": True, "confidence": 0.9,
            "evidence": "I play the cello"}
    return base | kw


class FakeStructured(FakeClaude):
    """FakeClaude that also answers reflection calls with scripted operations."""

    def __init__(self, operations, **kw):
        super().__init__(**kw)
        self.operations, self.reflection_prompts = operations, []

    async def structured(self, model, effort, system, prompt, schema):
        self.reflection_prompts.append(prompt)
        return {"operations": self.operations}, {}


# policy

def test_policy():
    assert decide(op()) == "active"                                          # explicit, confident
    assert decide(op(explicit=False, confidence=0.9)) == "active"            # safe confident inference
    assert decide(op(explicit=False, confidence=0.7)) == "proposed"          # unsure inference
    assert decide(op(explicit=False, sensitivity="personal")) == "proposed"  # personal inference
    assert decide(op(sensitivity="private", confidence=1.0)) == "proposed"   # private: always asked
    assert decide(op(confidence=0.3)) == "skip"


# lifecycle

def test_proposed_supersession_waits_for_approval(memory):
    old = memory.add("Boris works on project Orion.")
    new = memory.add("Boris works on project Vega.", status="proposed", replaces=old)
    assert memory.get(old)["status"] == "active"
    assert new not in [m["id"] for m in memory.search("project Vega")]  # proposed: not used yet
    assert memory.approve(new)
    assert memory.get(old)["status"] == "superseded" and memory.get(new)["status"] == "active"
    assert not memory.approve(new)  # only once


def test_reject_keeps_it_out_of_use(memory):
    mid = memory.add("Boris hates jazz.", status="proposed")
    assert memory.reject(mid)
    assert memory.search("jazz") == []
    assert [m["id"] for m in memory.search("jazz", statuses=("rejected",))] == [mid]


def test_edit_updates_search(memory, store):
    mid = memory.add("Boris lives in Ghent.")
    assert memory.edit(mid, content="Boris lives in Leuven.", tags=["home"])
    assert memory.search("Leuven")[0]["id"] == mid and memory.search("Ghent") == []
    m = memory.get(mid)
    assert m["tags"] == ["home"] and m["confirmed"] == 1
    events = [e["action"] for e in memory.feed()]
    assert events[0] == "edited"


def test_confirm(memory):
    mid = memory.add("Boris drinks tea.", confidence=0.6, confirmed=False)
    assert memory.confirm(mid)
    m = memory.get(mid)
    assert m["confirmed"] == 1 and m["confidence"] >= 0.95


# reflection

def test_reflection_applies_policy(memory):
    old = memory.add("Boris works on project Orion.")
    rejected = memory.add("Boris dislikes Mondays.", status="proposed")
    memory.reject(rejected)
    claude = FakeStructured([
        op(),                                                              # → active
        op(op="supersede", content="Boris works on project Vega.", replaces=old),  # → active, supersedes
        op(content="Boris seems stressed about money.", explicit=False, sensitivity="private"),  # → proposed
        op(op="confirm", content="", replaces=old),                       # old is superseded now: no-op
        op(op="supersede", content="x", replaces=9999),                    # invalid id: ignored
    ])
    done = asyncio.run(Reflector(claude, memory).reflect(1, "I play the cello, and I moved to Vega. Mondays...",
                                                         "Nice.", datetime(2026, 12, 19)))
    assert [d.get("status") for d in done] == ["active", "active", "proposed", None, "invalid"]
    assert memory.get(old)["status"] == "superseded"
    assert "rejected by Boris" in claude.reflection_prompts[0]  # it sees what was rejected
    assert all(m["source"] == "reflection:conversation:1" for m in memory.all(statuses=("active", "proposed"))
               if m["content"] != "Boris works on project Orion.")


def test_reflection_runs_after_turn_but_not_for_small_talk(settings, store, memory):
    claude = FakeStructured([op()], script=[[{"type": "text", "text": "Lovely."}]] * 2)
    ariel = make_ariel(settings, store, memory, claude)
    from ariel.memory.reflection import Reflector as R
    ariel.reflector = R(claude, memory)
    cid = store.current_conversation()

    async def go():
        for text in ("hey", "I've started playing the cello this year"):
            async for _ in ariel.turn(cid, text, channel="test"):
                pass
        await asyncio.gather(*ariel.background)
    asyncio.run(go())
    assert len(claude.reflection_prompts) == 1  # "hey" skipped
    assert "Lovely." in claude.reflection_prompts[0]
    assert memory.all()[0]["content"] == "Boris plays the cello."


# inspector API

@pytest.fixture
def client(settings, store, memory):
    from fastapi.testclient import TestClient

    from ariel.web.app import create_app
    from ariel.web.auth import hash_password
    app = create_app(make_ariel(settings, store, memory, FakeClaude()), store, hash_password("password1"))
    c = TestClient(app)
    assert c.get("/api/memories").status_code == 401
    assert c.post("/api/login", json={"password": "password1"}).status_code == 200
    return c


def test_status_for_the_status_command(client, memory):
    memory.add("Boris likes tea.")
    memory.add("Boris has a cat.", status="proposed")
    s = client.get("/api/status").json()
    assert s["memories"] == 1 and s["proposed"] == 1 and s["reviews"] == 0
    assert s["chat_model"] and s["deep_model"] and s["host"]


def test_inspector_api(client, memory):
    mid = client.post("/api/memories", json={"content": "Boris lives in Brussels.", "tags": ["home"]}).json()["id"]
    proposed = memory.add("Boris has a sister.", status="proposed")
    assert client.get("/api/memories/summary").json() == {"proposed": 1, "reviews": 0}
    assert [m["id"] for m in client.get("/api/memories?status=proposed").json()] == [proposed]
    assert client.post(f"/api/memories/{proposed}/approve").json()["status"] == "active"
    assert client.post(f"/api/memories/{proposed}/approve").status_code == 409
    assert client.patch(f"/api/memories/{mid}", json={"content": "Boris lives in Leuven."}).json()["content"] \
        == "Boris lives in Leuven."
    assert client.patch(f"/api/memories/{mid}", json={"kind": "nonsense"}).status_code == 422
    assert client.post("/api/memories", json={"content": "  "}).status_code == 422
    assert client.get("/api/memories?q=Leuven").json()[0]["id"] == mid
    assert client.get(f"/api/memories/{mid}/source").json()["exchange"] == []  # added by hand
    assert client.delete(f"/api/memories/{mid}").json() == {"deleted": mid}
    assert client.delete(f"/api/memories/{mid}").status_code == 404
    feed = client.get("/api/memories/feed").json()
    assert feed[0]["action"] == "deleted" and feed[0]["content"] is None
