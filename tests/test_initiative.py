"""Puck (D6): the morning brief and nudges. Code picks when and why; Ariel writes the words or says SKIP;
limits, quiet hours and dedupe hold; what was sent reaches the next conversation."""

import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

from conftest import FakeClaude, make_ariel

from ariel import initiative
from ariel.initiative import Initiative, language, quiet

TZ = ZoneInfo("Europe/Brussels")


class Writer(FakeClaude):
    """Answers complete() calls in turn and records the asks."""

    def __init__(self, answers=()):
        super().__init__()
        self.answers, self.asks = list(answers), []

    async def complete(self, model, effort, system, prompt):
        self.asks.append({"system": system, "prompt": prompt})
        return self.answers.pop(0) if self.answers else "Morning. A light day: one thing, the router."


def puck(settings, store, memory, answers=()):
    claude = Writer(answers)
    ariel = make_ariel(settings, store, memory, claude)
    pushed = []
    return Initiative(ariel, notify=lambda title, text: pushed.append((title, text))), claude, pushed


def at(hour, minute=0, day=24):
    return datetime(2026, 12, day, hour, minute, tzinfo=TZ)


def run(coroutine):
    return asyncio.run(coroutine)


def test_quiet_hours_cross_midnight():
    assert quiet(at(23)) and quiet(at(3)) and quiet(at(7, 59))
    assert not quiet(at(8)) and not quiet(at(21, 59))
    assert quiet(at(13), "12:00-14:00") and not quiet(at(15), "12:00-14:00")


def test_titles_follow_her_language():
    assert initiative.day_title(at(9), "French") == "Ariel · jeudi 24 décembre"
    assert initiative.day_title(at(9), "Dutch") == "Ariel · donderdag 24 december"
    assert initiative.day_title(at(9), "English") == "Ariel · Thursday 24 December"
    assert initiative.week_title("French") == "Ariel · ta semaine"


def test_language_follows_boris():
    assert language(["je pense que c'est pas mal", "oui mais pour moi"]) == "French"
    assert language(["ik heb het niet gezien maar goed"]) == "Dutch"
    assert language(["ok", "👍"]) == "English"   # unclear: English (D2)


def test_brief_once_a_morning_and_only_in_the_morning(settings, store, memory):
    p, claude, pushed = puck(settings, store, memory)
    assert run(p.tick(at(7, 0))) == []                         # before 07:30, and quiet: nothing
    sent = run(p.tick(at(7, 35)))
    assert [n["kind"] for n in sent] == ["brief"] and len(pushed) == 1
    assert pushed[0][0].startswith("Ariel · Thursday 24")
    assert run(p.tick(at(7, 40))) == [] and len(pushed) == 1   # once
    p2, _, pushed2 = puck(settings, store, memory)
    store.db.execute("DELETE FROM notifications")
    assert run(p2.tick(at(13, 0))) == [] and pushed2 == []     # missed the morning: no brief after noon
    assert "Language: English" in claude.asks[0]["prompt"]


def test_a_declined_brief_is_not_asked_again(settings, store, memory):
    p, claude, pushed = puck(settings, store, memory, answers=["SKIP"])
    assert run(p.brief(at(7, 31))) is None and run(p.brief(at(7, 36))) is None
    assert len(claude.asks) == 1 and pushed == []


def test_asked_brief_is_not_pushed_nor_the_mornings(settings, store, memory):
    p, _, pushed = puck(settings, store, memory)
    shown = run(p.brief(at(6, 0), asked=True))
    assert shown["kind"] == "brief-asked" and pushed == []
    assert run(p.tick(at(7, 31)))[0]["kind"] == "brief"


def test_nudges_overdue_and_stale_focus_with_limits(settings, store, memory, monkeypatch):
    p, claude, pushed = puck(settings, store, memory, answers=["SKIP", "The NAS backup task is two days late."])
    p.record("brief", "brief:2026-12-24", "Ariel", "Morning.", at(7, 30))  # the morning's brief is out
    work = p.ariel.work
    work.add_task("Renew the domain", due="2026-12-22")
    work.add_task("NAS backup", due="2026-12-21")
    pid = work.create_project("Homelab", focus=True, next_step="flash the router")
    store.db.execute("UPDATE projects SET updated_at = ? WHERE id = ?", (at(9).timestamp() - 8 * 86400, pid))
    reasons = p.reasons(at(10))
    assert [r.key.split(":")[0] for r in reasons] == ["overdue", "overdue", "stale"]
    assert "flash the router" in reasons[2].text

    first = run(p.tick(at(10)))                                # first reason: Ariel says SKIP, second is sent
    assert [n["kind"] for n in first] == ["nudge"] and pushed == [("Ariel", "The NAS backup task is two days late.")]
    assert p.was_sent(reasons[0].key)                          # the skipped one isn't asked again
    run(p.tick(at(10, 5)))                                     # third reason
    assert len(pushed) == 2
    assert run(p.tick(at(10, 10))) == []                       # nothing left: no repeats

    monkeypatch.setattr(initiative, "MAX_NUDGES", 2)
    work.add_task("Another", due="2026-12-20")
    assert run(p.tick(at(11))) == []                           # two nudges today: the cap holds
    assert run(p.tick(at(23, 0))) == []                      # and nothing in quiet hours


def test_nothing_is_written_while_thebe_is_unreachable(settings, store, memory):
    claude = Writer()
    p = Initiative(make_ariel(settings, store, memory, claude), notify=lambda t, x: None, ready=lambda: False)
    assert run(p.tick(at(7, 35))) == [] and claude.asks == []      # no Claude call, nothing recorded
    p.ready = lambda: True
    assert run(p.tick(at(7, 40)))[0]["kind"] == "brief"            # the next tick catches up


def test_sent_today_reaches_the_next_conversation(settings, store, memory):
    p, _, _ = puck(settings, store, memory)
    run(p.tick(at(7, 45)))
    text = p.today_text(at(9))
    assert "already sent Boris today" in text and "07:45 brief" in text and "the router" in text
    assert p.today_text(at(9, day=25)) == ""


def test_push_sends_utf8_title_as_query(monkeypatch):
    seen = {}

    class Response:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def read(self): return b""

    def urlopen(req, timeout):
        seen["url"], seen["body"], seen["method"] = req.full_url, req.data, req.get_method()
        return Response()
    monkeypatch.setattr(initiative.urllib.request, "urlopen", urlopen)
    initiative.push("Ariel · jeudi 24 décembre", "Bonne journée ✨")
    assert seen["method"] == "POST" and "title=Ariel+%C2%B7+jeudi" in seen["url"] and "click=" in seen["url"]
    assert seen["body"].decode() == "Bonne journée ✨"


def test_language_ignores_tool_results(settings, store, memory):
    p, _, _ = puck(settings, store, memory)
    store.append_turn(store.new_conversation(), [
        {"role": "user", "content": "je pense que c'est pas mal pour moi"},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "x", "content": "the and you is"}]}])
    assert p.language() == "French"


def test_soon_appointment_reason(settings, store, memory):
    p, _, _ = puck(settings, store, memory)

    class Cal:
        configured = ["personal"]

        def events(self, lo, hi):
            from ariel.calendars import Event
            return [Event("personal", "Dentist", at(11), at(11, 30), False, "Rue Haute 12"),
                    Event("work", "(busy)", at(11), at(12), False, ""),
                    Event("personal", "Later", at(15), at(16), False, "")], {}

        def summary(self, today):
            return ""
    p.ariel.calendars = Cal()
    reasons = p.reasons(at(10, 15))
    assert [r.text.split('"')[1] for r in reasons] == ["Dentist"] and "Rue Haute" in reasons[0].text
    assert reasons[0].key.startswith("soon:")


def test_weekly_review_sunday_evening_once(settings, store, memory):
    p, claude, pushed = puck(settings, store, memory, answers=["Quite a week."])
    work = p.ariel.work
    pid = work.create_project("Homelab", focus=True, next_step="flash the router")
    tid = work.add_task("Replace the UPS battery", project="Homelab")
    work.update_task(tid, status="done")
    work.add_task("Renew the domain", due="2026-12-29")
    sunday = datetime(2026, 12, 27, 18, 5, tzinfo=TZ)
    assert not p.review_due(sunday.replace(hour=17)) and not p.review_due(datetime(2026, 12, 26, 18, 5, tzinfo=TZ))
    assert not p.review_due(sunday.replace(hour=22, minute=30))   # quiet hours
    facts = p.week_facts(sunday)
    assert "Done this week: Replace the UPS battery (Homelab)" in facts
    assert f"p{pid} Homelab (focus)" in facts and "flash the router" in facts and "Renew the domain (due 2026-12-29)" in facts
    sent = run(p.tick(sunday))
    assert [n["kind"] for n in sent] == ["review"] and pushed == [("Ariel · your week", "Quite a week.")]
    assert "Done this week" in claude.asks[0]["prompt"]
    assert run(p.tick(sunday.replace(minute=30))) == [] or pushed[1:] == []   # not twice (nudges aside)
    assert sum(t == "Ariel · your week" for t, _ in pushed) == 1
