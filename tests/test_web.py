"""Internet access: server-side web tools are declared, a paused search turn resumes, searches and
cited sources are reported, unsafe links are dropped, and an unfinished turn is never stored."""

import asyncio

import pytest
from conftest import FakeClaude, make_ariel

from ariel.conversation.tools import ALL_TOOLS
from ariel.conversation.turn import MAX_ROUNDS, Event, TurnUnfinished

SEARCH = {"type": "server_tool_use", "id": "srv_1", "name": "web_search", "input": {"query": "bakery opening hours sunday"}}
RESULT = {"type": "web_search_tool_result", "tool_use_id": "srv_1", "content": []}
ANSWER = {"type": "text", "text": "It opens at 8.", "citations": [
    {"type": "web_search_result_location", "url": "https://example.be/hours", "title": "Opening hours"},
    {"type": "web_search_result_location", "url": "javascript:alert(1)", "title": "evil"},
]}


def run(ariel, cid, text):
    async def go():
        return [i async for i in ariel.turn(cid, text, channel="test")]
    return asyncio.run(go())


def test_web_tools_are_declared_with_approximate_location():
    names = {t["name"] for t in ALL_TOOLS}
    assert {"recall", "remember", "episodes", "about_me", "web_search", "web_fetch"} <= names
    search = next(t for t in ALL_TOOLS if t["name"] == "web_search")
    assert search["user_location"] == {"type": "approximate", "country": "BE", "timezone": "Europe/Brussels"}


def test_about_me_reads_her_own_docs_only(memory):
    from ariel.conversation.tools import run_tool
    r = run_tool(memory, "about_me", {"part": "overview"}, 1)
    assert not r.is_error and "Ariel" in r.result
    assert run_tool(memory, "about_me", {"part": "../../secrets.env"}, 1).is_error
    assert run_tool(memory, "about_me", {}, 1).is_error


def test_paused_search_resumes_and_sources_are_reported(settings, store, memory):
    claude = FakeClaude(script=[{"content": [SEARCH], "stop_reason": "pause_turn"}, [RESULT, ANSWER]])
    ariel = make_ariel(settings, store, memory, claude)
    cid = store.current_conversation()
    items = run(ariel, cid, "when does the bakery open on Sunday?")
    assert len(claude.calls) == 2                                      # resumed after pause_turn
    assert claude.calls[1]["messages"][-1]["content"] == [SEARCH]      # same turn sent back, no extra user text
    web = [i.data for i in items if isinstance(i, Event) and i.kind == "web"]
    assert web == [{"action": "searched", "what": "bakery opening hours sunday"}]
    [sources] = [i.data["items"] for i in items if isinstance(i, Event) and i.kind == "sources"]
    assert sources == [{"url": "https://example.be/hours", "title": "Opening hours"}]  # javascript: dropped
    assert store.transcript(cid)[-1]["text"] == "It opens at 8."


def test_unfinished_turn_is_not_stored(settings, store, memory):
    claude = FakeClaude(script=[{"content": [SEARCH], "stop_reason": "pause_turn"}] * MAX_ROUNDS)
    ariel = make_ariel(settings, store, memory, claude)
    cid = store.current_conversation()
    with pytest.raises(TurnUnfinished):
        run(ariel, cid, "search forever")
    assert store.api_messages(cid) == []
