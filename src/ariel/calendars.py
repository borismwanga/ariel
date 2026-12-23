"""Boris's calendars, read-only (V1), through each calendar's private iCal (ICS) address.

Google ("Secret address in iCal format"), Outlook.com and Microsoft 365 ("Publish a calendar" → ICS)
all offer one; a work calendar can be published as free/busy only (D5). An ICS address can't change
anything, but anyone holding it can read the calendar, so each one is a secret in secrets.env
(`calendar-<name>`), added with `ariel calendar add NAME`.

A Microsoft 365 account that can't publish outside the organisation is connected by signing in instead
(graph.py: Microsoft Graph, Calendars.Read, `ariel calendar connect NAME`), optionally busy-only.

Feeds are fetched on demand and kept for CACHE_SECONDS. Recurring events are expanded
(recurring-ical-events, exceptions included). A feed that fails never breaks a conversation: its error is
reported next to the events of the others.
"""

import logging
import time
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import icalendar
import recurring_ical_events

from ariel import graph
from ariel.config import Settings, _read_file, read_secret, secrets_path, write_secret

log = logging.getLogger(__name__)

PREFIX = "calendar-"
CACHE_SECONDS = 600
MAX_DAYS = 62


@dataclass
class Event:
    calendar: str
    title: str
    start: datetime
    end: datetime
    all_day: bool
    location: str = ""

    def describe(self, tz: ZoneInfo, today: date | None = None) -> str:
        day = self.start.date()
        label = f"{day:%a %d %b}"
        if today is not None:
            label = {0: "today", 1: "tomorrow", -1: "yesterday"}.get((day - today).days, label)
        if self.all_day:
            span = (self.end.date() - day).days
            when = f"{label}, all day" + (f" ({span} days)" if span > 1 else "")
        else:
            when = f"{label} {self.start:%H:%M}–{self.end:%H:%M}"
        where = f" · {self.location}" if self.location else ""
        return f"{when} · {self.title}{where} [{self.calendar}]"


def sources(path=None) -> dict[str, str]:
    """The configured calendars: name → "ics" (private address) or "graph" (Microsoft 365 sign-in)."""
    found = {}
    for k in _read_file(path or secrets_path()):
        if k.startswith(PREFIX):
            found[k[len(PREFIX):]] = "ics"
        elif k.startswith(graph.PREFIX):
            found[k[len(graph.PREFIX):]] = "graph"
    return dict(sorted(found.items()))


def names(path=None) -> list[str]:
    """The configured calendars (names only; addresses and tokens stay secret)."""
    return list(sources(path))


def add(name: str, url: str, path=None) -> None:
    name = name.strip().lower()
    if not name.replace("-", "").isalnum():
        raise ValueError("calendar names are letters, digits and dashes, like personal or work")
    url = url.strip().replace("webcal://", "https://", 1)
    if not url.startswith("https://"):
        raise ValueError("an ICS address starts with https:// (or webcal://)")
    write_secret(PREFIX + name, url, path)


def remove(name: str, path=None) -> bool:
    from ariel.config import remove_secret
    name = name.strip().lower()
    return remove_secret(PREFIX + name, path) | remove_secret(graph.PREFIX + name, path)


class Calendars:
    def __init__(self, settings: Settings, fetch=None, graph_factory=None):
        self.settings = settings
        self.tz = ZoneInfo(settings.timezone)
        self.fetch = fetch or self._download   # name, url → bytes (replaceable in tests)
        self.cache: dict[str, tuple[float, icalendar.Calendar]] = {}
        self.graph_factory = graph_factory or (lambda name: graph.GraphCalendar(name, self.path))
        self.graphs: dict[str, graph.GraphCalendar] = {}
        self.graph_cache: dict[tuple, tuple[float, list[dict]]] = {}

    @property
    def path(self):
        return self.settings.data_dir / "secrets.env"

    @property
    def configured(self) -> list[str]:
        return names(self.path)

    def events(self, start: date, end: date) -> tuple[list[Event], dict[str, str]]:
        """Events from `start` to `end` (inclusive), all calendars, in time order; and errors per calendar."""
        if end < start or (end - start).days > MAX_DAYS:
            raise ValueError(f"the range must run forward and cover at most {MAX_DAYS} days")
        lo = datetime.combine(start, datetime.min.time(), self.tz)
        hi = datetime.combine(end + timedelta(days=1), datetime.min.time(), self.tz)
        found, errors = [], {}
        for name, kind in sources(self.path).items():
            try:
                if kind == "graph":
                    found += self._graph_events(name, lo, hi)
                    continue
                cal = self._calendar(name)
                for item in recurring_ical_events.of(cal).between(lo, hi):
                    if item.name == "VEVENT" and str(item.get("STATUS", "")).upper() != "CANCELLED":
                        found.append(self._event(name, item))
            except Exception as e:  # one bad feed must not hide the others
                log.warning("calendar %s: %r", name, e)
                errors[name] = f"{type(e).__name__}: {e}"[:200]
        found.sort(key=lambda e: (e.start, not e.all_day))
        return found, errors

    def summary(self, today: date) -> str:
        """For the system prompt at the start of a conversation: today and tomorrow."""
        if not self.configured:
            return ""
        events, errors = self.events(today, today + timedelta(days=1))
        lines = ["# Boris's calendar", "", "Today and tomorrow, as they stood when this conversation started "
                 "(the calendar tool has the latest and any other dates):"]
        lines += [f"- {e.describe(self.tz, today)}" for e in events] or ["- nothing scheduled"]
        lines += [f"- (calendar '{n}' couldn't be read: {err})" for n, err in errors.items()]
        return "\n".join(lines)

    # helpers

    def _graph_events(self, name: str, lo: datetime, hi: datetime) -> list[Event]:
        """A Microsoft 365 calendar via Graph. Free time and cancelled meetings are left out; in busy-only
        mode nothing but the time and the kind of busy is kept."""
        cal = self.graphs.setdefault(name, self.graph_factory(name))
        key = (name, lo, hi)
        cached = self.graph_cache.get(key)
        if cached and time.monotonic() - cached[0] < CACHE_SECONDS:
            items = cached[1]
        else:
            items = cal.events(lo, hi, self.settings.timezone)
            self.graph_cache[key] = (time.monotonic(), items)
        busy_only = cal.mode == "busy-only"
        out = []
        for item in items:
            show = item.get("showAs", "busy")
            if item.get("isCancelled") or show == "free":
                continue
            start = graph.parse_time(item["start"]["dateTime"]).replace(tzinfo=self.tz)
            end = graph.parse_time(item["end"]["dateTime"]).replace(tzinfo=self.tz)
            kind = {"oof": "(out of office)", "tentative": "(tentative)", "workingElsewhere": "(working elsewhere)"}
            if busy_only:
                title, where = kind.get(show, "(busy)"), ""
            elif item.get("sensitivity") in ("private", "confidential"):
                title, where = "(private)", ""
            else:
                title = (item.get("subject") or "").strip() or kind.get(show, "(busy)")
                where = ((item.get("location") or {}).get("displayName") or "").strip()
            out.append(Event(name, title, start, end, bool(item.get("isAllDay")), where))
        return out

    def _calendar(self, name: str) -> icalendar.Calendar:
        cached = self.cache.get(name)
        if cached and time.monotonic() - cached[0] < CACHE_SECONDS:
            return cached[1]
        url = read_secret(PREFIX + name, self.settings.data_dir / "secrets.env")
        if not url:
            raise ValueError("no address stored")
        cal = icalendar.Calendar.from_ical(self.fetch(name, url))
        self.cache[name] = (time.monotonic(), cal)
        return cal

    def _event(self, name: str, item) -> Event:
        start = item["DTSTART"].dt
        end = item["DTEND"].dt if "DTEND" in item else None
        all_day = not isinstance(start, datetime)
        if all_day:
            start = datetime.combine(start, datetime.min.time(), self.tz)
            end = datetime.combine(end, datetime.min.time(), self.tz) if end else start + timedelta(days=1)
        else:
            start = start.astimezone(self.tz) if start.tzinfo else start.replace(tzinfo=self.tz)
            if end is None:
                end = start + (item["DURATION"].dt if "DURATION" in item else timedelta(0))
            end = end.astimezone(self.tz) if end.tzinfo else end.replace(tzinfo=self.tz)
        title = str(item.get("SUMMARY", "")).strip() or "(busy)"
        return Event(name, title, start, end, all_day, str(item.get("LOCATION", "")).strip())

    @staticmethod
    def _download(name: str, url: str) -> bytes:
        req = urllib.request.Request(url, headers={"User-Agent": "Ariel/1 (calendar, read-only)"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.read()
