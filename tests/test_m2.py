"""M2 tests: memories (add, supersede, delete, search, travel rules), profile, effort, tools, recall."""

import asyncio

from conftest import FakeClaude, make_ariel

from ariel.conversation.context import system_blocks
from ariel.conversation.tools import run_tool
from ariel.conversation.turn import Event
from ariel.router.effort import EffortClassifier


def run_turn(ariel, cid, text, deep=False):
    async def go():
        return [item async for item in ariel.turn(cid, text, channel="test", deep=deep)]
    return asyncio.run(go())


def test_supersede_keeps_history(memory):
    old = memory.add("Boris works on the billing migration project.", tags=["work"])
    new = memory.add("Boris now leads the data platform team.", tags=["work"], replaces=old)
    assert [m["id"] for m in memory.all()] == [new]
    past = memory.get(old)
    assert past["status"] == "superseded" and past["superseded_by"] == new and past["valid_to"]
    assert [m["id"] for m in memory.search("billing migration project", include_past=True)][0] == old
    assert old not in [m["id"] for m in memory.search("billing migration project")]


def test_delete_removes_everything_but_the_fact_of_deletion(memory, store):
    mid = memory.add("Boris has a secret recipe for lasagne.")
    assert memory.delete(mid)
    assert memory.get(mid) is None and memory.search("lasagne recipe") == []
    events = store.db.execute("SELECT action, detail FROM memory_events WHERE memory_id = ?", (mid,)).fetchall()
    assert [e["action"] for e in events] == ["created", "deleted"]
    assert all("lasagne" not in (e["detail"] or "") for e in events)


def test_search_finds_by_keyword_and_meaning(memory, store):
    memory.add("Boris's sister lives in Ghent.")
    memory.add("Boris drinks tea in the evening.")
    assert store.vector, "sqlite-vec should load in tests"
    assert "Ghent" in memory.search("where does my sister live")[0]["content"]


def test_sealed_memories_never_travel(memory):
    memory.add("Boris's medical results are in the blue folder.", sensitivity="sealed")
    memory.add("Boris prefers short answers in the morning.", kind="procedural")
    assert memory.search("medical results blue folder") == []
    assert [m["kind"] for m in memory.profile()] == ["procedural"]


def test_profile_is_frozen_per_conversation(settings, store, memory):
    memory.add("Boris is called Boris.", stability="core")
    ariel = make_ariel(settings, store, memory, FakeClaude(script=[[{"type": "text", "text": "Hi."}]] * 3))
    cid = store.current_conversation()
    run_turn(ariel, cid, "hello there friend")
    memory.add("Boris lives in Belgium.", stability="core")
    run_turn(ariel, cid, "and again my friend")
    systems = [c["system"] for c in ariel.claude.calls]
    assert systems[0] == systems[1]  # unchanged mid-conversation: cache and thinking stay valid
    assert "Belgium" not in systems[1][-1]["text"]
    later = store.new_conversation()
    run_turn(ariel, later, "new conversation now")
    assert "Belgium" in ariel.claude.calls[2]["system"][-1]["text"]


def test_recalled_memories_go_in_the_note_once(settings, store, memory):
    memory.add("Boris's sister lives in Ghent.")
    ariel = make_ariel(settings, store, memory, FakeClaude(script=[[{"type": "text", "text": "Ok."}]] * 2))
    cid = store.current_conversation()
    run_turn(ariel, cid, "tell me about my sister in Ghent")
    run_turn(ariel, cid, "my sister in Ghent again please")
    notes = [m["content"] for m in store.api_messages(cid) if m["role"] == "system" and m["content"]]
    assert "Ghent" in notes[0] and "Ghent" not in notes[1]  # not repeated within a conversation


def test_remember_tool_round(settings, store, memory):
    old = memory.add("Boris works on the billing migration project.")
    script = [
        [{"type": "tool_use", "id": "tu_1", "name": "remember",
          "input": {"content": "Boris now leads the data platform team.", "kind": "semantic",
                    "stability": "stable", "sensitivity": "normal", "tags": ["work"], "replaces": old}}],
        [{"type": "text", "text": "Noted, congratulations."}],
    ]
    ariel = make_ariel(settings, store, memory, FakeClaude(script=script))
    cid = store.current_conversation()
    items = run_turn(ariel, cid, "I changed projects, I lead the data platform team now")
    events = [i for i in items if isinstance(i, Event) and i.kind == "memory"]
    assert events and events[0].data["action"] == "remembered" and events[0].data["replaces"] == old
    assert memory.get(old)["status"] == "superseded"
    roles = [m["role"] for m in store.api_messages(cid)]
    assert roles[-3:] == ["assistant", "user", "assistant"]  # tool_use, tool_result, final answer
    assert store.transcript(cid)[-1]["text"] == "Noted, congratulations."


def test_tool_inputs_are_validated(memory):
    assert run_tool(memory, "remember", {"content": "x", "kind": "nonsense", "stability": "core",
                                         "sensitivity": "normal"}, 1).is_error
    assert run_tool(memory, "remember", {"content": "x", "kind": "semantic", "stability": "core",
                                         "sensitivity": "sealed"}, 1).is_error  # Ariel can't seal
    assert run_tool(memory, "remember", {"content": "x", "kind": "semantic", "stability": "core",
                                         "sensitivity": "normal", "replaces": True}, 1).is_error
    assert run_tool(memory, "recall", "not a dict", 1).is_error
    assert run_tool(memory, "nope", {}, 1).is_error


def test_effort_rules_and_change_messages(settings, store, memory):
    clf = EffortClassifier(None)  # embedder down: rules only
    assert clf.classify("hey")[0] == "low"
    assert clf.classify("Réfléchis bien : est-ce que je déménage ?")[0] == "high"
    assert clf.classify("x " * 400)[0] == "medium"

    ariel = make_ariel(settings, store, memory, FakeClaude(script=[[{"type": "text", "text": "Ok."}]] * 3))
    ariel.effort = clf
    cid = store.current_conversation()
    run_turn(ariel, cid, "hey")                                    # low = the default: no message
    run_turn(ariel, cid, "think carefully: should I move?")       # → high
    run_turn(ariel, cid, "thanks")                                 # → back to low
    changes = [m["output_config"]["effort"] for m in store.api_messages(cid) if "output_config" in m]
    assert changes == ["high", "low"]


def test_effort_classifier_with_embeddings(memory):
    from conftest import FakeEmbedder
    clf = EffortClassifier(FakeEmbedder())
    level, reason = clf.classify("should I accept the job offer or stay where I am right now?")
    assert level == "high" and reason.startswith("nearest")


def test_system_blocks_profile_placeholder(settings):
    assert "Nothing yet" in system_blocks(settings.persona_dir, [])[-1]["text"]
