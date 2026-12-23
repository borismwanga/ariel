"""Boris's calendars, read-only (V1), through each calendar's private iCal (ICS) address.

Google ("Secret address in iCal format"), Outlook.com and Microsoft 365 ("Publish a calendar" → ICS)
all offer one; a work calendar can be published as free/busy only (D5). An ICS address can't change
anything, but anyone holding it can read the calendar, so each one is a secret in secrets.env
(`calendar-<name>`), added with `ariel calendar add NAME`.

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


def names(path=None) -> list[str]:
    """The configured calendars (names only; the addresses stay secret)."""
    return sorted(k[len(PREFIX):] for k in _read_file(path or secrets_path()) if k.startswith(PREFIX))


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
    return remove_secret(PREFIX + name.strip().lower(), path)


class Calendars:
    def __init__(self, settings: Settings, fetch=None):
        self.settings = settings
        self.tz = ZoneInfo(settings.timezone)
        self.fetch = fetch or self._download   # name, url → bytes (replaceable in tests)
        self.cache: dict[str, tuple[float, icalendar.Calendar]] = {}

    @property
    def configured(self) -> list[str]:
        return names(self.settings.data_dir / "secrets.env")

    def events(self, start: date, end: date) -> tuple[list[Event], dict[str, str]]:
        """Events from `start` to `end` (inclusive), all calendars, in time order; and errors per calendar."""
        if end < start or (end - start).days > MAX_DAYS:
            raise ValueError(f"the range must run forward and cover at most {MAX_DAYS} days")
        lo = datetime.combine(start, datetime.min.time(), self.tz)
        hi = datetime.combine(end + timedelta(days=1), datetime.min.time(), self.tz)
        found, errors = [], {}
        for name in self.configured:
            try:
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
