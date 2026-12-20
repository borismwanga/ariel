"""Projects and tasks: the model, the summary Ariel starts each conversation with, her tools, and /api."""

import asyncio
from datetime import date

import pytest
from conftest import FakeClaude, make_ariel

from ariel.conversation.tools import run_tool
from ariel.work import Work, WorkError

TODAY = date(2026, 12, 20)


@pytest.fixture
def work(store):
    return Work(store.db)


def test_project_lifecycle_and_history(work):
    pid = work.create_project("Vega", area="work", description="New data platform", next_step="write the API spec")
    work.update_project(pid, status="paused", blockers="waiting for Claire's review")
    work.update_project(pid, note="API spec first draft done", note_kind="progress")
    kinds = [e["kind"] for e in work.log(pid)]
    assert kinds == ["progress", "blocker", "status", "created"]   # newest first
    assert work.project(pid)["status"] == "paused"
    with pytest.raises(WorkError):
        work.create_project("vega")                                 # names are unique, any case
    with pytest.raises(WorkError):
        work.update_project(pid, status="finished")
    with pytest.raises(WorkError):
        work.update_project(pid, due="next friday")


def test_find_by_id_name_or_unique_part(work):
    a = work.create_project("Homelab migration")
    work.create_project("Home Assistant setup")
    assert work.find_project(str(a))["id"] == a
    assert work.find_project("homelab MIGRATION")["id"] == a
    assert work.find_project("migration")["id"] == a
    assert work.find_project("home") is None                       # ambiguous: two match


def test_tasks_order_and_logging(work):
    pid = work.create_project("Vega")
    later = work.add_task("Review the schema", "Vega", due="2026-12-28")
    soon = work.add_task("Call the bank", priority="high", due="2026-12-21")
    loose = work.add_task("Buy a new keyboard")
    assert [t["id"] for t in work.tasks()] == [soon, later, loose]   # by due date, undated last
    assert [t["id"] for t in work.tasks(due_before="2026-12-22")] == [soon]
    work.update_task(later, status="done")
    assert work.task(later)["done_at"] and work.done_recently(pid)[0]["id"] == later
    assert any("done" in e["text"] for e in work.log(pid))
    with pytest.raises(WorkError):
        work.add_task("x", "no such project")


def test_summary_for_the_system_prompt(work):
    assert "Nothing tracked yet" in work.summary(TODAY)
    pid = work.create_project("Vega", area="work", next_step="API spec", focus=True)
    work.add_task("Call the bank", due="2026-12-21")
    work.add_task("Review the schema", "Vega")
    text = work.summary(TODAY)
    assert f"[p{pid}] Vega" in text and "this week's focus" in text and "next: API spec" in text
    assert "1 open task" in text and "due 2026-12-21 (tomorrow)" in text


def test_ariel_tools(work, memory):
    created = run_tool(memory, "project", {"action": "create", "name": "Vega", "area": "work",
                                           "next_step": "API spec"}, 7, work=work)
    assert not created.is_error and created.event["action"] == "work"
    added = run_tool(memory, "task", {"action": "add", "title": "Write the API spec", "project": "vega",
                                      "due": "2026-12-23"}, 7, work=work)
    assert not added.is_error
    tid = work.tasks()[0]["id"]
    assert work.tasks()[0]["source"] == "conversation:7"
    done = run_tool(memory, "task", {"action": "done", "id": tid}, 7, work=work)
    assert "done" in done.result
    view = run_tool(memory, "work_view", {"scope": "project", "project": "Vega"}, 7, work=work)
    assert "Recently done" in view.result and "History" in view.result
    progress = run_tool(memory, "project", {"action": "update", "project": "Vega", "note": "spec approved",
                                            "note_kind": "decision", "blockers": ""}, 7, work=work)
    assert not progress.is_error and work.log(work.find_project("Vega")["id"])[0]["kind"] == "decision"
    assert run_tool(memory, "task", {"action": "add", "title": "x", "due": "friday"}, 7, work=work).is_error
    assert run_tool(memory, "task", {"action": "done"}, 7, work=work).is_error        # id missing
    assert run_tool(memory, "project", {"action": "update", "project": "nope"}, 7, work=work).is_error
    assert run_tool(memory, "work_view", {"scope": "overview"}, 7).is_error          # no work store


def test_summary_is_frozen_into_each_new_conversation(settings, store, memory):
    ariel = make_ariel(settings, store, memory, FakeClaude(script=[[{"type": "text", "text": "Ok."}]] * 2))
    ariel.work.create_project("Vega", next_step="API spec")
    cid = store.new_conversation()

    async def go():
        async for _ in ariel.turn(cid, "hello there friend", channel="test"):
            pass
    asyncio.run(go())
    assert "Vega" in ariel.claude.calls[0]["system"][-1]["text"]


def test_work_api(settings, store, memory):
    from fastapi.testclient import TestClient

    from ariel.web.app import create_app
    from ariel.web.auth import hash_password
    c = TestClient(create_app(make_ariel(settings, store, memory, FakeClaude()), store, hash_password("password1")))
    assert c.get("/api/work").status_code == 401
    c.post("/api/login", json={"password": "password1"})
    pid = c.post("/api/projects", json={"name": "Vega", "area": "work"}).json()["id"]
    tid = c.post("/api/tasks", json={"title": "Call the bank", "project": str(pid), "due": "2026-12-21"}).json()["id"]
    data = c.get("/api/work").json()
    assert data["projects"][0]["tasks"][0]["id"] == tid
    assert c.patch(f"/api/tasks/{tid}", json={"status": "done"}).json()["status"] == "done"
    assert c.patch(f"/api/projects/{pid}", json={"focus": True, "note": "kick-off done"}).json()["focus"] == 1
    assert c.patch(f"/api/projects/{pid}", json={"due": "soon"}).status_code == 422
    assert c.post("/api/projects", json={"name": "vega"}).status_code == 422
    assert c.delete(f"/api/projects/{pid}").json() == {"deleted": pid}
    assert c.get("/work").status_code == 200
