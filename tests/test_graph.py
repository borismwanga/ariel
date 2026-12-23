"""Microsoft 365 via Graph: device code sign-in, refresh-token rotation, paging, and what Ariel may see
(free and cancelled left out, private stays private, busy-only keeps only the time)."""

import json
from datetime import date

import pytest

from ariel import calendars, graph
from ariel.calendars import Calendars


class FakeMicrosoft:
    """Plays the sign-in endpoints and Graph; records what was asked."""

    def __init__(self, polls=("authorization_pending", "slow_down", None)):
        self.polls, self.calls, self.refreshes = list(polls), [], 0

    def post(self, url, fields):
        self.calls.append((url, fields))
        if url.endswith("/devicecode"):
            return {"device_code": "dc", "user_code": "ABCD-1234", "verification_uri": "https://microsoft.com/devicelogin",
                    "interval": 1, "expires_in": 600, "message": "Open https://microsoft.com/devicelogin, enter ABCD-1234"}
        if fields.get("grant_type", "").endswith("device_code"):
            error = self.polls.pop(0)
            return {"error": error} if error else {"access_token": "at0", "refresh_token": "rt1", "expires_in": 3600}
        if fields.get("grant_type") == "refresh_token":
            self.refreshes += 1
            assert fields["refresh_token"] == f"rt{self.refreshes}"     # always the newest one
            return {"access_token": f"at{self.refreshes}", "refresh_token": f"rt{self.refreshes + 1}", "expires_in": 3600}
        raise AssertionError(url)

    def get(self, url, headers):
        assert headers["Authorization"].startswith("Bearer at") and "Europe/Brussels" in headers["Prefer"]
        if "page2" in url:
            return {"value": [ev("Private 1:1", "2026-12-24T11:00:00.0000000", sensitivity="private")]}
        return {"@odata.nextLink": "https://graph.microsoft.com/v1.0/me/calendarView?page2", "value": [
            ev("Sprint review", "2026-12-24T09:30:00.0000000", location="Room 4"),
            ev("Focus time", "2026-12-24T13:00:00.0000000", show="free"),
            ev("Cancelled sync", "2026-12-24T15:00:00.0000000", cancelled=True),
            ev("Day off", "2026-12-26T00:00:00.0000000", end="2026-12-27T00:00:00.0000000", show="oof", all_day=True),
        ]}


def ev(subject, start, end=None, show="busy", cancelled=False, sensitivity="normal", location="", all_day=False):
    end = end or start.replace(":00:00.", ":30:00.") if ":00:00." in start else start
    return {"subject": subject, "start": {"dateTime": start}, "end": {"dateTime": end}, "showAs": show,
            "isCancelled": cancelled, "sensitivity": sensitivity, "isAllDay": all_day,
            "location": {"displayName": location}}


def connected(settings, mode):
    ms = FakeMicrosoft()
    path = settings.data_dir / "secrets.env"
    said = []
    graph.connect("work", "contoso.example", "client-id", mode, path, say=said.append, post=ms.post,
                  sleep=lambda s: None)
    assert "ABCD-1234" in said[0]
    cal = Calendars(settings, graph_factory=lambda name: graph.GraphCalendar(name, path, post=ms.post, get=ms.get))
    return ms, cal, path


def test_device_code_sign_in_waits_then_stores_the_refresh_token(settings):
    ms, cal, path = connected(settings, "details")
    stored = json.loads(path.read_text().split("msgraph-work=", 1)[1].splitlines()[0])
    assert stored == {"tenant": "contoso.example", "client": "client-id", "mode": "details", "refresh": "rt1"}
    assert calendars.sources(path) == {"work": "graph"}
    assert ms.calls[0][1]["scope"] == graph.SCOPE and "Calendars.Read" in graph.SCOPE


def test_sign_in_refused_or_bad_mode(settings):
    path = settings.data_dir / "secrets.env"
    with pytest.raises(graph.GraphError):
        graph.connect("work", "t", "c", "details", path, say=lambda m: None,
                      post=FakeMicrosoft(polls=["authorization_declined"]).post, sleep=lambda s: None)
    with pytest.raises(ValueError):
        graph.connect("work", "t", "c", "everything", path, say=lambda m: None)


def test_details_mode(settings):
    ms, cal, _ = connected(settings, "details")
    events, errors = cal.events(date(2026, 12, 24), date(2026, 12, 27))
    assert errors == {}
    titles = [e.title for e in events]
    assert titles == ["Sprint review", "(private)", "Day off"]           # free and cancelled left out, 2 pages
    review = events[0]
    assert review.location == "Room 4" and review.start.hour == 9 and str(review.start.tzinfo) == "Europe/Brussels"
    assert events[2].all_day
    cal.events(date(2026, 12, 24), date(2026, 12, 27))                    # cached: no second sign-in
    assert ms.refreshes == 1


def test_busy_only_mode_keeps_only_the_time(settings):
    _, cal, _ = connected(settings, "busy-only")
    events, _ = cal.events(date(2026, 12, 24), date(2026, 12, 27))
    assert [e.title for e in events] == ["(busy)", "(busy)", "(out of office)"]
    assert all(e.location == "" for e in events)


def test_rotated_refresh_token_is_saved(settings):
    ms, cal, path = connected(settings, "details")
    work = graph.GraphCalendar("work", path, post=ms.post, get=ms.get)
    work.token()
    assert graph.load("work", path)["refresh"] == "rt2"
    again = graph.GraphCalendar("work", path, post=ms.post, get=ms.get)   # a restart: memory empty
    again.token()
    assert graph.load("work", path)["refresh"] == "rt3"


def test_expired_sign_in_is_reported_not_fatal(settings):
    path = settings.data_dir / "secrets.env"
    graph.save("work", {"tenant": "t", "client": "c", "mode": "details", "refresh": "old"}, path)
    calendars.add("personal", "https://example.invalid/p.ics", path)
    expired = lambda url, fields: {"error": "invalid_grant", "error_description": "AADSTS70008: expired\r\ntrace"}  # noqa: E731
    cal = Calendars(settings, fetch=lambda n, u: b"BEGIN:VCALENDAR\nVERSION:2.0\nEND:VCALENDAR\n",
                    graph_factory=lambda name: graph.GraphCalendar(name, path, post=expired, get=None))
    events, errors = cal.events(date(2026, 12, 24), date(2026, 12, 24))
    assert "work" in errors and "sign in again" in errors["work"] and "trace" not in errors["work"]
    assert "personal" not in errors


def test_remove_forgets_either_kind(settings):
    _, _, path = connected(settings, "details")
    assert calendars.remove("work", path) and calendars.sources(path) == {}
