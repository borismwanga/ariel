"""Puck: Ariel's initiative (D6). A morning brief, a few well-timed nudges during the day, and a weekly
review on Sunday evening, pushed to Boris's phone through Thebe (ntfy). Tapping a notification opens
Ariel.

Code decides when and whether there is a reason (deterministic, testable); Ariel writes the words in her
own voice, and may decide a nudge isn't worth sending. Hard limits, in code: at most MAX_NUDGES a day,
nothing in quiet hours, never the same nudge twice. Everything sent is kept (`notifications`), so her next
conversation knows what she told Boris this morning.

Privacy: Thebe forwards only a message id upstream (ntfy.sh → Apple push); the phone fetches the text
from Thebe itself, so the content stays home.
"""

import asyncio
import json
import logging
import os
import re
import sqlite3
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

log = logging.getLogger(__name__)

NOTIFY_URL = os.environ.get("ARIEL_NOTIFY_URL", "http://192.168.1.41:8081/ariel")
OPEN_URL = os.environ.get("ARIEL_OPEN_URL", "https://ariel.sol.lan")
BRIEF_AT = os.environ.get("ARIEL_BRIEF_TIME", "07:30")
QUIET = os.environ.get("ARIEL_QUIET_HOURS", "22:00-08:00")
REVIEW_AT = os.environ.get("ARIEL_REVIEW_TIME", "sun 18:00")   # day and time; goes out until quiet hours
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
MAX_NUDGES = int(os.environ.get("ARIEL_MAX_NUDGES", "3"))
STALE_DAYS = 5          # a focus project untouched this long is worth a word
SOON_MINUTES = (30, 75)  # an appointment starting in this window gets a heads-up

SCHEMA = """
CREATE TABLE IF NOT EXISTS notifications (
    id    INTEGER PRIMARY KEY,
    kind  TEXT NOT NULL,      -- brief, nudge, review, skipped (Ariel chose not to send), *-asked
    key   TEXT NOT NULL,      -- what it was about: brief:2026-12-24, overdue:t12, … (never sent twice)
    title TEXT NOT NULL,
    text  TEXT NOT NULL,
    at    REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS notifications_at ON notifications (at);
"""

BRIEF_ASK = """[Morning brief, written by you for Boris's phone. Not a conversation: nobody asked yet.]
Write this morning's brief from what you know: today's calendar, tasks due or overdue, this week's focus,
anything worth a heads-up. In your own voice, warm and short: at most 5 short lines, plain text (no
markdown, no lists with symbols), under 600 characters. If the day is empty, say so in a line, and mention
the one thing worth doing. Language: {language}. Today is {today}."""

NUDGE_ASK = """[A possible nudge to Boris's phone, written by you. Not a conversation.]
Reason: {reason}
Write one short notification (at most 2 sentences, under 220 characters, plain text) that says why now,
in your own voice, kind and not naggy. If, knowing Boris, this isn't worth interrupting for right now,
answer exactly SKIP. Language: {language}. Now: {now}."""

REVIEW_ASK = """[Weekly review, written by you for Boris's phone. Not a conversation: nobody asked yet.]
Look back at the week and ahead to the next one, from the facts below and what you know of Boris: what
got done (credit it, briefly), what moved and what stalled, and the one or two things that matter most
next week (deadlines, a crowded day, a focus project that needs a step). Honest and warm, not a report.
Plain text, no markdown or symbols, at most 8 short lines, under 1000 characters. If the week was empty,
say so kindly in two lines. Language: {language}. Today is {today}.

{facts}"""

WORDS = {
    "French": {"je", "tu", "est", "pas", "que", "les", "une", "des", "pour", "avec", "moi", "c'est", "mais", "oui"},
    "Dutch": {"het", "een", "ik", "niet", "wat", "maar", "voor", "mijn", "dat", "ook", "heb", "jij", "goed"},
    "English": {"the", "and", "you", "is", "my", "what", "have", "it's", "for", "with", "this", "that", "yes"},
}

TITLES = {  # notification titles in Ariel's language: weekdays, months, the weekly review
    "French": (("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"),
               ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
                "octobre", "novembre", "décembre"), "ta semaine"),
    "Dutch": (("maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"),
              ("januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus", "september",
               "oktober", "november", "december"), "je week"),
}


def day_title(now: datetime, lang: str) -> str:
    if lang not in TITLES:
        return f"Ariel · {now:%A %d %B}"
    days, months, _ = TITLES[lang]
    return f"Ariel · {days[now.weekday()]} {now.day} {months[now.month - 1]}"


def week_title(lang: str) -> str:
    return f"Ariel · {TITLES[lang][2] if lang in TITLES else 'your week'}"


@dataclass
class Reason:
    key: str     # dedupe key: one nudge per reason, ever
    text: str    # for Ariel: what and why now
    rank: int    # lower first


def hhmm(value: str) -> tuple[int, int]:
    h, m = value.split(":")
    return int(h), int(m)


def quiet(now: datetime, hours: str = QUIET) -> bool:
    start, end = (hhmm(x) for x in hours.split("-"))
    t = (now.hour, now.minute)
    return (start <= t or t < end) if start > end else (start <= t < end)


def language(texts: list[str]) -> str:
    """The language Boris mostly writes in lately (rough word counts); English when unclear (D2)."""
    counts = {lang: 0 for lang in WORDS}
    for t in texts:
        for w in re.findall(r"[a-zà-ÿ']+", t.lower()):
            for lang, words in WORDS.items():
                counts[lang] += w in words
    best = max(counts, key=counts.get)
    return best if counts[best] >= 3 else "English"


class Initiative:
    def __init__(self, ariel, notify=None, ready=None):
        self.ariel = ariel
        # Is Thebe reachable? Checked before writing anything, so an unreachable phone never costs a
        # Claude call every 5 minutes. Tests that inject `notify` are always ready.
        self.ready = ready or ((lambda: True) if notify else thebe_up)
        self.db: sqlite3.Connection = ariel.store.db
        self.tz = ZoneInfo(ariel.settings.timezone)
        self.notify = notify or push
        self.db.executescript(SCHEMA)
        ariel.initiative = self

    # what was sent

    def sent(self, since: float) -> list[dict]:
        return [dict(r) for r in self.db.execute(
            "SELECT * FROM notifications WHERE at >= ? ORDER BY id", (since,))]

    def was_sent(self, key: str) -> bool:
        return self.db.execute("SELECT 1 FROM notifications WHERE key = ?", (key,)).fetchone() is not None

    def today_text(self, now: datetime) -> str:
        """For the system prompt of a new conversation: what Ariel already told Boris today."""
        start = datetime.combine(now.date(), datetime.min.time(), self.tz).timestamp()
        items = self.sent(start)
        if not items:
            return ""
        lines = ["# What you already sent Boris today (phone notifications)", ""]
        lines += [f"- {datetime.fromtimestamp(n['at'], self.tz):%H:%M} {n['kind']}: {n['text']}" for n in items]
        return "\n".join(lines)

    # reasons for a nudge (code, not the model)

    def reasons(self, now: datetime) -> list[Reason]:
        today, work, out = now.date(), self.ariel.work, []
        for t in work.tasks(due_before=(today - timedelta(days=1)).isoformat()):
            out.append(Reason(f"overdue:t{t['id']}:{today}", f"task t{t['id']} \"{t['title']}\" was due {t['due']} "
                              f"and is still open", 1))
        if now.hour >= 15:
            for t in work.tasks(due_before=today.isoformat()):
                if t["due"] == today.isoformat():
                    out.append(Reason(f"today:t{t['id']}", f"task t{t['id']} \"{t['title']}\" is due today and "
                                      "still open; the afternoon is going", 2))
        for p in work.projects(("active",)):
            if p["focus"]:
                idle = (now.timestamp() - p["updated_at"]) / 86400
                if idle >= STALE_DAYS:
                    out.append(Reason(f"stale:p{p['id']}:{today.isocalendar()[1]}",
                                      f"focus project p{p['id']} \"{p['name']}\" hasn't moved in {int(idle)} days"
                                      + (f"; next step: {p['next_step']}" if p["next_step"] else "")
                                      + (f"; blocked by: {p['blockers']}" if p["blockers"] else ""), 3))
        cal = self.ariel.calendars
        if cal and cal.configured:
            events, _ = cal.events(today, today)
            for e in events:
                minutes = (e.start - now).total_seconds() / 60
                if not e.all_day and SOON_MINUTES[0] <= minutes <= SOON_MINUTES[1] and e.title != "(busy)":
                    out.append(Reason(f"soon:{e.calendar}:{e.start.isoformat()}",
                                      f"\"{e.title}\" starts at {e.start:%H:%M} (in {int(minutes)} minutes)"
                                      + (f", at {e.location}" if e.location else ""), 0))
        return sorted(out, key=lambda r: r.rank)

    # the two jobs

    async def brief(self, now: datetime, asked: bool = False, test: bool = False) -> dict | None:
        """The morning brief, once a day, pushed. `asked` (`ariel brief`): a fresh one, shown, not pushed;
        `test` (`ariel brief --push`): pushed now; neither counts as the morning's."""
        key = f"brief-test:{now.timestamp()}" if test else f"brief:{now.date()}"
        if not (asked or test) and self.was_sent(key):
            return None
        lang = self.language()
        text = await self.write(BRIEF_ASK.format(language=lang, today=f"{now:%A %d %B %Y}"))
        if not text or text.upper().startswith("SKIP"):
            if not (asked or test):
                self.record("skipped", key, "", "", now)  # declined: not asked again every 5 minutes
            return None
        if asked:
            return self.record("brief-asked", f"asked:{now.timestamp()}", "Ariel", text, now)
        return self.send("brief", key, day_title(now, lang), text, now)

    def review_due(self, now: datetime) -> bool:
        day, at = REVIEW_AT.split()
        return (DAYS[now.weekday()] == day.lower()[:3] and (now.hour, now.minute) >= hhmm(at)
                and not quiet(now))

    def week_facts(self, now: datetime) -> str:
        """What happened in the last 7 days and what's coming in the next 7: facts, not judgements."""
        since, today = now.timestamp() - 7 * 86400, now.date()
        db, out = self.db, []
        done = db.execute("SELECT t.title, p.name AS project FROM tasks t LEFT JOIN projects p ON p.id = t.project_id"
                          " WHERE t.status = 'done' AND t.done_at >= ? ORDER BY t.done_at", (since,)).fetchall()
        out.append("Done this week: " + ("; ".join(f"{r['title']}" + (f" ({r['project']})" if r["project"] else "")
                                                   for r in done) or "nothing marked done"))
        moves = db.execute("SELECT p.name, l.kind, l.text FROM project_log l JOIN projects p ON p.id = l.project_id"
                           " WHERE l.at >= ? AND l.kind != 'task' ORDER BY l.at", (since,)).fetchall()
        if moves:
            out.append("Project notes this week: " + "; ".join(f"{r['name']} [{r['kind']}] {r['text']}" for r in moves))
        work = self.ariel.work
        for p in work.projects(("active",)):
            idle = int((now.timestamp() - p["updated_at"]) / 86400)
            out.append(f"Active project p{p['id']} {p['name']}" + (" (focus)" if p["focus"] else "")
                       + f": last moved {idle} days ago" + (f"; next step: {p['next_step']}" if p["next_step"] else "")
                       + (f"; blocked by: {p['blockers']}" if p["blockers"] else "")
                       + (f"; due {p['due']}" if p["due"] else ""))
        ahead = work.tasks(due_before=(today + timedelta(days=7)).isoformat())
        if ahead:
            out.append("Open tasks due by next week: " + "; ".join(
                f"{t['title']} (due {t['due']}" + (", overdue)" if t["due"] < today.isoformat() else ")") for t in ahead))
        cal = self.ariel.calendars
        if cal and cal.configured:
            events, errors = cal.events(today + timedelta(days=1), today + timedelta(days=7))
            if events:
                out.append("Calendar next week: " + "; ".join(e.describe(self.tz, today) for e in events[:40]))
            if errors:
                out.append("Calendars not readable right now: " + ", ".join(errors))
        from ariel.memory.memories import PROFILE_TRAVELS, sql_in  # same travel rules as the system prompt
        diary = db.execute("SELECT content FROM memories WHERE kind = 'episodic' AND status = 'active'"
                           f" AND source LIKE 'episode:%' AND sensitivity IN {sql_in(PROFILE_TRAVELS)}"
                           " AND valid_from >= ? ORDER BY valid_from", (since,)).fetchall()
        if diary:
            out.append("Your diary of this week's conversations: " + " | ".join(r["content"] for r in diary))
        return "\n".join(f"- {line}" for line in out)

    async def review(self, now: datetime, asked: bool = False) -> dict | None:
        """The weekly review, once a week, pushed. `asked` (`ariel review`): shown, not pushed."""
        key = f"review:{now.isocalendar()[0]}-W{now.isocalendar()[1]}"
        if not asked and self.was_sent(key):
            return None
        facts = await asyncio.to_thread(self.week_facts, now)
        lang = self.language()
        text = await self.write(REVIEW_ASK.format(language=lang, today=f"{now:%A %d %B %Y}", facts=facts))
        if not text or text.upper().startswith("SKIP"):
            if not asked:
                self.record("skipped", key, "", "", now)
            return None
        if asked:
            return self.record("review-asked", f"asked:{now.timestamp()}", "Ariel", text, now)
        return self.send("review", key, week_title(lang), text, now)

    async def nudge(self, now: datetime) -> dict | None:
        if quiet(now):
            return None
        start = datetime.combine(now.date(), datetime.min.time(), self.tz).timestamp()
        if sum(n["kind"] == "nudge" for n in self.sent(start)) >= MAX_NUDGES:
            return None
        for reason in await asyncio.to_thread(self.reasons, now):
            if self.was_sent(reason.key):
                continue
            text = await self.write(NUDGE_ASK.format(reason=reason.text, language=self.language(),
                                                     now=f"{now:%A %H:%M}"))
            if text.strip().upper().startswith("SKIP"):
                self.record("skipped", reason.key, "", "", now)  # considered once; not asked again
                continue
            return self.send("nudge", reason.key, "Ariel", text, now)
        return None

    async def tick(self, now: datetime | None = None) -> list[dict]:
        """Called every few minutes by the server: the brief or the weekly review when it's time, else
        maybe one nudge.
        The brief is expected, so quiet hours don't apply to it; but it only goes out between BRIEF_AT
        and noon: a brief arriving after lunch is pointless, so a morning with Ariel down is skipped."""
        now = now or datetime.now(self.tz)
        done = []
        if not await asyncio.to_thread(self.ready):
            log.warning("Thebe unreachable (%s): no brief or nudge this time", NOTIFY_URL)
            return done
        if hhmm(BRIEF_AT) <= (now.hour, now.minute) < (12, 0) and (b := await self.brief(now)):
            done.append(b)
        elif self.review_due(now) and (r := await self.review(now)):
            done.append(r)
        elif (n := await self.nudge(now)):
            done.append(n)
        return done

    # helpers

    def language(self) -> str:
        rows = self.db.execute("SELECT content FROM messages WHERE role = 'user' ORDER BY id DESC LIMIT 30")
        texts = []
        for r in rows:
            content = json.loads(r["content"])
            if isinstance(content, str):  # tool results are lists: not Boris's words
                texts.append(content)
        return language(texts)

    async def write(self, ask: str) -> str:
        """Ariel's own words: her full character and what she knows, one short reply, nothing stored."""
        a, s = self.ariel, self.ariel.settings
        today = datetime.now(self.tz).date()
        agenda = await asyncio.to_thread(a.calendars.summary, today) if a.calendars else ""
        from ariel.conversation.context import system_blocks
        system = system_blocks(s.persona_dir, a.memory.profile(), a.memory.recent_episodes(),
                               "\n\n".join(x for x in (a.work.summary(today), agenda) if x))
        return (await a.claude.complete(s.chat_model, "low", system, ask)).strip()

    def send(self, kind: str, key: str, title: str, text: str, now: datetime) -> dict:
        self.notify(title, text)
        return self.record(kind, key, title, text, now)

    def record(self, kind: str, key: str, title: str, text: str, now: datetime) -> dict:
        nid = self.db.execute("INSERT INTO notifications (kind, key, title, text, at) VALUES (?, ?, ?, ?, ?)",
                              (kind, key, title, text, now.timestamp())).lastrowid
        return {"id": nid, "kind": kind, "key": key, "title": title, "text": text}


def thebe_up() -> bool:
    base = NOTIFY_URL.rsplit("/", 1)[0]
    try:
        with urllib.request.urlopen(f"{base}/v1/health", timeout=5) as r:
            return r.status == 200
    except Exception:
        return False


def push(title: str, text: str) -> None:
    """One notification through Thebe (ntfy). Tapping it opens Ariel. Title and options go as query
    parameters, which carry UTF-8 safely (HTTP headers don't)."""
    query = urllib.parse.urlencode({"title": title, "click": OPEN_URL, "tags": "crescent_moon"})
    req = urllib.request.Request(f"{NOTIFY_URL}?{query}", text.encode("utf-8"), method="POST")
    with urllib.request.urlopen(req, timeout=10) as r:
        r.read()
