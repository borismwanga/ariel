"""M4 tests: episodes (diary), the episodes tool, recent episodes in the profile, consolidation, backup."""

import asyncio
import sqlite3
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from conftest import FakeClaude

from ariel.conversation.context import system_blocks
from ariel.conversation.tools import run_tool
from ariel.memory import consolidation
from ariel.memory.episodes import Episodes

TZ = ZoneInfo("Europe/Brussels")


class FakeDiary(FakeClaude):
    def __init__(self, answers):
        super().__init__()
        self.answers, self.prompts = list(answers), []

    async def structured(self, model, effort, system, prompt, schema):
        self.prompts.append(prompt)
        return self.answers.pop(0), {}


def entry(summary="Boris planned the homelab migration to new hardware.", keep=True, sensitivity="normal"):
    return {"worth_keeping": keep, "summary": summary, "topics": ["homelab", "Work "], "sensitivity": sensitivity}


def talk(store, cid, *pairs):
    for user, ariel in pairs:
        store.append_turn(cid, [{"role": "user", "content": user},
                                {"role": "system", "content": "note"},
                                {"role": "assistant", "content": [{"type": "text", "text": ariel}]}])


def age(store, cid, seconds):
    store.db.execute("UPDATE conversations SET last_at = last_at - ? WHERE id = ?", (seconds, cid))


def test_quiet_conversation_becomes_a_dated_episode(store, memory):
    cid = store.new_conversation()
    talk(store, cid, ("Let's plan the homelab migration", "Sure. New hardware first?"))
    episodes = Episodes(FakeDiary([entry()]), store, memory, "Europe/Brussels")
    assert asyncio.run(episodes.run_due()) == []          # not quiet yet
    age(store, cid, 3600)
    [mid] = asyncio.run(episodes.run_due())
    m = memory.get(mid)
    started = datetime.fromtimestamp(m["valid_from"], TZ)
    assert m["kind"] == "episodic" and m["source"] == f"episode:conversation:{cid}"
    assert m["content"].startswith(f"{started:%A %d %B %Y}")
    assert m["tags"] == ["conversation", "homelab", "work"]
    assert asyncio.run(episodes.run_due()) == []          # nothing new: no second entry


def test_small_talk_leaves_no_entry_and_new_part_gets_its_own(store, memory):
    cid = store.new_conversation()
    talk(store, cid, ("hey", "Hey."))
    age(store, cid, 3600)
    diary = FakeDiary([entry(keep=False), entry("Boris decided to buy a NAS.")])
    episodes = Episodes(diary, store, memory, "Europe/Brussels")
    assert asyncio.run(episodes.run_due()) == []
    talk(store, cid, ("I'll buy a NAS after all", "Good call."))
    age(store, cid, 3600)
    [mid] = asyncio.run(episodes.run_due())
    assert "NAS" in memory.get(mid)["content"]
    assert "hey" not in diary.prompts[1]                  # only the new part was summarized


def test_messages_arriving_during_a_summary_are_not_skipped(store, memory):
    cid = store.new_conversation()
    talk(store, cid, ("first part", "ok"))
    first_batch = store.unsummarized(cid)
    talk(store, cid, ("second part, arrived meanwhile", "ok"))
    store.mark_summarized(cid, first_batch[-1]["id"])
    assert [l["text"] for l in store.unsummarized(cid)][0] == "second part, arrived meanwhile"


def test_episodes_tool_by_date(memory):
    day = datetime(2026, 12, 18, 20, 0, tzinfo=TZ).timestamp()
    memory.add("Friday 18 December 2026 (evening): Boris talked about the NAS.", kind="episodic",
               source="episode:conversation:1", at=day)
    memory.add("A fact, not an episode.", kind="episodic", source="manual", at=day)
    found = run_tool(memory, "episodes", {"start": "2026-12-18", "end": "2026-12-18"}, 1, tz=TZ)
    assert "NAS" in found.result and "A fact" not in found.result
    assert "No diary" in run_tool(memory, "episodes", {"start": "2026-12-19", "end": "2026-12-19"}, 1, tz=TZ).result
    assert run_tool(memory, "episodes", {"start": "2026-12-19", "end": "2026-12-01"}, 1, tz=TZ).is_error
    assert run_tool(memory, "episodes", {"start": "yesterday", "end": "today"}, 1, tz=TZ).is_error
    assert run_tool(memory, "episodes", {"start": "2026-01-01", "end": "2026-12-31"}, 1, tz=TZ).is_error


def test_recent_episodes_in_profile(settings, memory):
    for i in range(5):
        memory.add(f"Episode {i}.", kind="episodic", source="episode:conversation:1", at=time.time() - 1000 + i)
    memory.add("Private episode.", kind="episodic", source="episode:conversation:2", sensitivity="private")
    text = system_blocks(settings.persona_dir, [], memory.recent_episodes())[-1]["text"]
    assert "Episode 2." in text and "Episode 4." in text and "Episode 1." not in text
    assert "Private" not in text and "last conversations" in text


def test_consolidation_apply_validates_everything(memory):
    a = memory.add("Boris lives in Brussels.")
    b = memory.add("Boris lives in Brussels, Belgium.")
    c = memory.add("Boris prefers short answers.", kind="procedural")
    d = memory.add("Boris lives in Leuven.")
    done = consolidation.apply(memory, {
        "merges": [{"keep": b, "duplicates": [a, c, 999]}],   # c: other kind, 999: unknown → skipped
        "reviews": [{"kind": "contradiction", "ids": [b, d], "note": "Brussels or Leuven?"},
                    {"kind": "stale", "ids": [999], "note": "?"}],             # unknown id → skipped
    })
    assert done["merged"] == [(b, a)] and len(done["reviews"]) == 1
    assert memory.get(a)["status"] == "superseded" and memory.get(c)["status"] == "active"
    again = consolidation.apply(memory, {"merges": [], "reviews": [
        {"kind": "contradiction", "ids": [d, b], "note": "same again"}]})
    assert again["reviews"] == []                                             # no duplicate review
    [review] = memory.open_reviews()
    assert [m["id"] for m in review["memories"]] == [b, d]
    assert memory.resolve_review(review["id"]) and memory.open_reviews() == []


def test_consolidation_leaves_out_sealed_and_episodes(memory):
    memory.add("Boris likes tea.")
    memory.add("Sealed thing.", sensitivity="sealed")
    memory.add("An episode.", kind="episodic", source="episode:conversation:1")
    params = consolidation.request_params(consolidation.lasting(memory), "Saturday 19 December 2026")
    text = params["messages"][0]["content"]
    assert "tea" in text and "Sealed" not in text and "episode" not in text.lower().split("memories:")[1]


def test_backup_snapshot_is_consistent(settings, store, memory, tmp_path):
    from ariel.nightly import snapshot
    memory.add("Boris likes tea.")
    info = snapshot(settings.db_path, tmp_path / "copy.db")
    assert info["memories"] == 1 and info["bytes"] > 0
    copy = sqlite3.connect(tmp_path / "copy.db")
    assert copy.execute("SELECT content FROM memories").fetchone()[0] == "Boris likes tea."
