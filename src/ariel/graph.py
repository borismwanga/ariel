"""Microsoft 365 calendars through Microsoft Graph (read-only), for accounts that don't allow publishing an
ICS address outside the organisation.

Setup (in the work tenant, by its admins): an app registration with the delegated permission
Calendars.Read and "Allow public client flows". Ariel signs in with the device code flow: Uranus prints a
short code, Boris signs in with the work account in any browser. The refresh token (which Microsoft
rotates on every use) is stored in secrets.env as `msgraph-<name>`, with the tenant, the client id and the
mode:
  details    titles, times and locations (events marked private stay "(private)")
  busy-only  only when Boris is busy, never what (as a published free/busy feed would show)
"""

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

from ariel.config import read_secret, write_secret

PREFIX = "msgraph-"
LOGIN = "https://login.microsoftonline.com/{tenant}/oauth2/v2.0/{endpoint}"
SCOPE = "offline_access https://graph.microsoft.com/Calendars.Read"
VIEW = "https://graph.microsoft.com/v1.0/me/calendarView"
MODES = ("details", "busy-only")


class GraphError(RuntimeError):
    pass


def post_form(url: str, fields: dict) -> dict:
    req = urllib.request.Request(url, urllib.parse.urlencode(fields).encode(),
                                 {"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            return json.load(e)  # OAuth errors come back as JSON with "error"
        except Exception:
            raise GraphError(f"HTTP {e.code} from Microsoft sign-in") from None


def connect(name: str, tenant: str, client: str, mode: str, path, say=print, post=post_form,
            sleep=time.sleep) -> None:
    """Device code sign-in. `say` shows Microsoft's instructions (URL and code) to Boris."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {', '.join(MODES)}")
    code = post(LOGIN.format(tenant=tenant, endpoint="devicecode"), {"client_id": client, "scope": SCOPE})
    if "device_code" not in code:
        raise GraphError(code.get("error_description") or code.get("error") or "device code refused")
    say(code.get("message") or f"Open {code['verification_uri']} and enter {code['user_code']}")
    interval, deadline = int(code.get("interval", 5)), time.monotonic() + int(code.get("expires_in", 900))
    while time.monotonic() < deadline:
        sleep(interval)
        token = post(LOGIN.format(tenant=tenant, endpoint="token"), {
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code", "client_id": client,
            "device_code": code["device_code"]})
        error = token.get("error")
        if error == "authorization_pending":
            continue
        if error == "slow_down":
            interval += 5
            continue
        if error:
            raise GraphError(token.get("error_description", error).split("\r\n")[0])
        if "refresh_token" not in token:
            raise GraphError("no refresh token: is offline_access allowed for this app?")
        save(name, {"tenant": tenant, "client": client, "mode": mode, "refresh": token["refresh_token"]}, path)
        return
    raise GraphError("the sign-in code expired before it was used")


def save(name: str, config: dict, path) -> None:
    write_secret(PREFIX + name, json.dumps(config, separators=(",", ":")), path)


def load(name: str, path) -> dict | None:
    raw = read_secret(PREFIX + name, path)
    return json.loads(raw) if raw else None


class GraphCalendar:
    """One connected Microsoft 365 calendar. Access tokens are kept in memory until they expire."""

    def __init__(self, name: str, path, post=post_form, get=None):
        self.name, self.path, self.post = name, path, post
        self.get = get or self._get
        self.access, self.expires = None, 0.0

    @property
    def mode(self) -> str:
        return (load(self.name, self.path) or {}).get("mode", "details")

    def token(self) -> str:
        if self.access and time.time() < self.expires - 60:
            return self.access
        config = load(self.name, self.path)
        if not config:
            raise GraphError("not connected")
        token = self.post(LOGIN.format(tenant=config["tenant"], endpoint="token"), {
            "grant_type": "refresh_token", "client_id": config["client"], "refresh_token": config["refresh"],
            "scope": SCOPE})
        if "access_token" not in token:
            raise GraphError((token.get("error_description") or token.get("error") or "refresh refused")
                             .split("\r\n")[0] + " (sign in again: ariel calendar connect)")
        if token.get("refresh_token"):  # Microsoft rotates refresh tokens: always keep the newest
            save(self.name, {**config, "refresh": token["refresh_token"]}, self.path)
        self.access, self.expires = token["access_token"], time.time() + int(token.get("expires_in", 3600))
        return self.access

    def events(self, lo: datetime, hi: datetime, timezone: str) -> list[dict]:
        """Raw events between lo and hi, every page, in Boris's timezone."""
        query = urllib.parse.urlencode({
            "startDateTime": lo.isoformat(), "endDateTime": hi.isoformat(), "$top": "200",
            "$select": "subject,start,end,isAllDay,location,showAs,isCancelled,sensitivity"})
        url, items = f"{VIEW}?{query}", []
        while url:
            page = self.get(url, {"Authorization": f"Bearer {self.token()}",
                                  "Prefer": f'outlook.timezone="{timezone}"'})
            items += page.get("value", [])
            url = page.get("@odata.nextLink")
        return items

    @staticmethod
    def _get(url: str, headers: dict) -> dict:
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            try:
                message = json.load(e)["error"]["message"]
            except Exception:
                message = f"HTTP {e.code}"
            raise GraphError(f"Microsoft Graph: {message}") from None


def parse_time(value: str) -> datetime:
    """Graph gives '2026-12-24T09:30:00.0000000' (7 decimals); Python takes up to 6."""
    head, _, frac = value.partition(".")
    return datetime.fromisoformat(head + (f".{frac[:6]}" if frac else ""))
