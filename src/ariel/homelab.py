"""The home lab (Sol), read-only (V1). Ariel sees what Boris's dashboards see, and nothing she can change.

Two sources, both already on Jupiter and neither needing a key:
- Orrery Home's snapshot (display only, no login): Sol, the VMs and PCs, and each service's probe.
- Thebe (ntfy): `sol-alerts` (Uptime Kuma: down / up) and `sol-updates` (Diun: new images). Thebe keeps
  messages 12 hours, so every few minutes they're copied into Ariel's own database (`homelab_events`):
  that gives her "what went down this week?".

Only GET requests, to those two addresses. Starting, stopping or updating anything is Orrery Control's
job, behind its login, and stays out of Ariel's reach.
"""

import json
import logging
import os
import sqlite3
import time
import urllib.request
from datetime import datetime

log = logging.getLogger(__name__)

SNAPSHOT_URL = os.environ.get("ARIEL_ORRERY_URL", "http://192.168.1.41:3012/api/snapshot")
NTFY_BASE = os.environ.get("ARIEL_NTFY_BASE", "http://192.168.1.41:8081")
TOPICS = {"sol-alerts": "alert", "sol-updates": "update"}
CACHE_SECONDS = 60
MAX_DAYS = 31

SCHEMA = """
CREATE TABLE IF NOT EXISTS homelab_events (
    id       TEXT PRIMARY KEY,   -- ntfy's message id: each event is kept once
    kind     TEXT NOT NULL,      -- alert, update
    title    TEXT NOT NULL,
    message  TEXT NOT NULL,
    priority INTEGER NOT NULL DEFAULT 3,
    at       REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS homelab_events_at ON homelab_events (at);
"""


def get(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=10) as r:
        return r.read()


def duration(seconds: float) -> str:
    seconds = int(seconds or 0)
    days, hours, minutes = seconds // 86400, seconds % 86400 // 3600, seconds % 3600 // 60
    return f"{days}d {hours}h" if days else f"{hours}h {minutes}m" if hours else f"{minutes}m"


class Homelab:
    def __init__(self, db: sqlite3.Connection, tz, fetch=None):
        self.db, self.tz = db, tz
        self.fetch = fetch or get       # url → bytes (replaceable in tests)
        self.cache: tuple[float, dict] | None = None
        self.db.executescript(SCHEMA)

    # what's running now

    def snapshot(self) -> dict:
        if self.cache and time.monotonic() - self.cache[0] < CACHE_SECONDS:
            return self.cache[1]
        data = json.loads(self.fetch(SNAPSHOT_URL))
        self.cache = (time.monotonic(), data)
        return data

    def status(self) -> str:
        try:
            snap = self.snapshot()
        except Exception as e:
            return f"Orrery Home can't be reached right now ({type(e).__name__}), so the lab's state is unknown."
        lines = [f"Sol home lab, as Orrery Home saw it at {self._time(snap.get('at'))}:"]
        host = snap.get("host") or {}
        if host:
            lines.append(f"- {host.get('name', 'sol')} (Proxmox host): {host.get('status', '?')}"
                         + self._load(host) + f", up {duration(host.get('uptime'))}")
        for vm in snap.get("vms") or []:
            what = {"qemu": f"VM {vm.get('id')}", "lxc": f"container {vm.get('id')}", "pc": "PC"}.get(vm.get("kind"), vm.get("kind"))
            up = f", up {duration(vm.get('uptime'))}" if vm.get("status") == "running" else ""
            note = f" ({vm['note'].lower()})" if vm.get("note") else ""
            lines.append(f"- {vm.get('name')}{note}, {what}: {vm.get('status', '?')}" + self._load(vm) + up)
        services = snap.get("services") or []
        if services:
            lines.append("Services (each probed by Orrery):")
            for s in services:
                probe = s.get("probe") or {}
                state = {"live": f"up ({probe.get('ms')} ms)", "down": "DOWN", "off": "not probed"}.get(
                    probe.get("state"), probe.get("state", "?"))
                role = f" ({s['role'].lower().replace('.', ' ')})" if s.get("role") else ""
                where = f" on {s['planet']}" if s.get("planet") else ""
                lines.append(f"- {s.get('name', '').title()}{role}{where}: {state}")
        blind = [f"{k} ({v.get('state')})" for k, v in (snap.get("sources") or {}).items()
                 if v.get("state") not in ("live",)]
        if blind:
            lines.append("Orrery can't see everything right now: " + ", ".join(blind)
                         + ". Don't draw conclusions about what those cover.")
        return "\n".join(lines)

    @staticmethod
    def _load(item: dict) -> str:
        out = []
        if item.get("cpu") is not None and item.get("status") in ("online", "running"):
            out.append(f"CPU {item['cpu'] * 100:.0f}% of {item.get('cpus', '?')}")
        if item.get("memTotal"):
            out.append(f"memory {item['memUsed'] / item['memTotal'] * 100:.0f}%")
        return f" ({', '.join(out)})" if out else ""

    def _time(self, iso: str | None) -> str:
        """Orrery is written in Go: '2026-12-23T22:07:19.295523856Z'. Seconds are enough."""
        try:
            return datetime.fromisoformat(str(iso).split(".")[0].rstrip("Z") + "+00:00").astimezone(
                self.tz).strftime("%H:%M")
        except ValueError:
            return "an unknown time"

    # what happened

    def sync(self) -> int:
        """Copy Thebe's recent alerts and updates into Ariel's database. Returns how many were new."""
        new = 0
        for topic, kind in TOPICS.items():
            raw = self.fetch(f"{NTFY_BASE}/{topic}/json?poll=1&since=12h")
            for line in raw.decode("utf-8", "replace").splitlines():
                try:
                    m = json.loads(line)
                except ValueError:
                    continue
                if m.get("event") != "message":
                    continue
                new += self.db.execute(
                    "INSERT OR IGNORE INTO homelab_events (id, kind, title, message, priority, at) VALUES (?,?,?,?,?,?)",
                    (m["id"], kind, m.get("title") or "", m.get("message") or "", int(m.get("priority") or 3),
                     float(m["time"]))).rowcount
        return new

    def events(self, days: int = 1, kind: str | None = None) -> str:
        days = max(1, min(int(days or 1), MAX_DAYS))
        try:
            self.sync()
        except Exception as e:  # the saved history still answers
            log.warning("homelab sync: %r", e)
        since = time.time() - days * 86400
        where, args = "at >= ?", [since]
        if kind:
            where += " AND kind = ?"; args.append(kind)
        rows = self.db.execute(f"SELECT * FROM homelab_events WHERE {where} ORDER BY at", args).fetchall()
        label = {"alert": "alerts (Uptime Kuma: down / up)", "update": "available updates (Diun)"}.get(
            kind, "alerts and updates")
        if not rows:
            return f"No {label} in the last {days} day(s)."
        lines = [f"Home lab {label}, last {days} day(s), oldest first:"]
        for r in rows:
            when = datetime.fromtimestamp(r["at"], self.tz).strftime("%a %d %b %H:%M")
            message = " ".join(r["message"].split())[:200]
            lines.append(f"- {when} [{r['kind']}] {r['title']}" + (f": {message}" if message else ""))
        return "\n".join(lines)
