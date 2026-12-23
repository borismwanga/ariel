"""Calendars (read-only ICS): adding and removing addresses, recurring events with exceptions, all-day and
UTC events, cancelled events, a broken feed beside a working one, the tool, and the system-prompt summary."""

import asyncio
from dataclasses import replace
from datetime import date
from zoneinfo import ZoneInfo

import pytest
from conftest import FakeClaude, make_ariel

from ariel import calendars
from ariel.calendars import Calendars
from ariel.conversation.tools import run_tool

TZ = ZoneInfo("Europe/Brussels")

PERSONAL = b"""BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:standup
DTSTART;TZID=Europe/Brussels:20261221T093000
DTEND;TZID=Europe/Brussels:20261221T100000
RRULE:FREQ=WEEKLY;BYDAY=MO
EXDATE;TZID=Europe/Brussels:20261228T093000
SUMMARY:Stand-up
LOCATION:Office
END:VEVENT
BEGIN:VEVENT
UID:holiday
DTSTART;VALUE=DATE:20261224
DTEND;VALUE=DATE:20261227
SUMMARY:Christmas at home
END:VEVENT
BEGIN:VEVENT
UID:dentist
DTSTART:20261222T130000Z
DTEND:20261222T133000Z
SUMMARY:Dentist
END:VEVENT
BEGIN:VEVENT
UID:gone
DTSTART:20261222T150000Z
DTEND:20261222T160000Z
STATUS:CANCELLED
SUMMARY:Cancelled thing
END:VEVENT
END:VCALENDAR
"""

WORK_BUSY = b"""BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:w1
DTSTART;TZID=Europe/Brussels:20261222T140000
DTEND;TZID=Europe/Brussels:20261222T150000
END:VEVENT
END:VCALENDAR
"""


@pytest.fixture
def cal(settings):
    path = settings.data_dir / "secrets.env"
    calendars.add("personal", "webcal://calendar.example/private.ics", path)
    calendars.add("work", "https://outlook.example/busy.ics", path)
    calendars.add("broken", "https://broken.example/x.ics", path)

    def fetch(name, url):
        assert url.startswith("https://")                 # webcal:// was rewritten to https://
        if name == "broken":
            raise OSError("feed unreachable")
        return {"personal": PERSONAL, "work": WORK_BUSY}[name]
    return Calendars(settings, fetch=fetch)


def test_addresses_are_validated_and_removable(settings):
    path = settings.data_dir / "secrets.env"
    with pytest.raises(ValueError):
        calendars.add("personal", "http://insecure.example/x.ics", path)
    with pytest.raises(ValueError):
        calendars.add("bad name!", "https://x.example/x.ics", path)
    calendars.add("Personal", "https://x.example/x.ics", path)
    assert calendars.names(path) == ["personal"]
    assert calendars.remove("personal", path) and calendars.names(path) == []


def test_events_recurring_allday_utc_cancelled_and_broken(cal):
    events, errors = cal.events(date(2026, 12, 21), date(2027, 1, 4))
    titles = [(e.start.date().isoformat(), e.title) for e in events]
    assert ("2026-12-21", "Stand-up") in titles and ("2027-01-04", "Stand-up") in titles
    assert ("2026-12-28", "Stand-up") not in titles                     # the exception
    assert "Cancelled thing" not in [e.title for e in events]
    dentist = next(e for e in events if e.title == "Dentist")
    assert dentist.start.hour == 14 and str(dentist.start.tzinfo) == "Europe/Brussels"  # 13:00 UTC → 14:00 CET
    holiday = next(e for e in events if e.title == "Christmas at home")
    assert holiday.all_day and "all day (3 days)" in holiday.describe(TZ)
    busy = next(e for e in events if e.calendar == "work")
    assert busy.title == "(busy)"
    assert "broken" in errors and "unreachable" in errors["broken"]
    with pytest.raises(ValueError):
        cal.events(date(2026, 12, 21), date(2027, 6, 1))                # more than 62 days


def test_tool_and_summary(cal, memory):
    r = run_tool(memory, "calendar", {"start": "2026-12-22", "end": "2026-12-22"}, 1, tz=TZ, calendars=cal)
    assert not r.is_error and "Dentist" in r.result and "(busy)" in r.result and "couldn't be read" in r.result
    assert run_tool(memory, "calendar", {"start": "tomorrow", "end": "x"}, 1, tz=TZ, calendars=cal).is_error
    assert run_tool(memory, "calendar", {"start": "2026-12-22", "end": "2026-12-22"}, 1, tz=TZ).is_error
    text = cal.summary(date(2026, 12, 21))
    assert "today 09:30–10:00 · Stand-up · Office [personal]" in text
    assert "tomorrow 14:00–14:30 · Dentist" in text


def test_agenda_is_frozen_into_new_conversations(settings, store, memory, cal):
    ariel = make_ariel(settings, store, memory, FakeClaude(script=[[{"type": "text", "text": "Ok."}]]))
    ariel.calendars = cal
    cid = store.new_conversation()

    async def go():
        async for _ in ariel.turn(cid, "what's on today friend", channel="test"):
            pass
    asyncio.run(go())
    assert "# Boris's calendar" in ariel.claude.calls[0]["system"][-1]["text"]


def test_no_calendars_means_no_section(settings):
    empty = Calendars(replace(settings), fetch=lambda n, u: b"")
    assert empty.summary(date(2026, 12, 21)) == ""
