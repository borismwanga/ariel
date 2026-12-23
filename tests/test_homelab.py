"""Home lab, read-only: Orrery Home's snapshot as text, Thebe's alerts kept past its 12-hour cache, and the
homelab tool. A fake Orrery and Thebe; no network."""

import json
import time
from zoneinfo import ZoneInfo

from ariel import homelab
from ariel.conversation.tools import run_tool
from ariel.homelab import Homelab

NOW = time.time()
SNAPSHOT = {
    "at": "2026-12-23T22:07:19.295523856Z",
    "sources": {"proxmox": {"state": "live"}, "kuma": {"state": "off"}, "portainer": {"state": "nosignal"}},
    "host": {"name": "sol", "status": "online", "cpu": 0.011, "cpus": 8, "memUsed": 0, "memTotal": 0, "uptime": 28358},
    "vms": [
        {"id": 100, "name": "jupiter", "kind": "qemu", "status": "running", "cpu": 0.0087, "cpus": 4,
         "memUsed": 4, "memTotal": 8, "uptime": 3 * 86400 + 7200, "note": "DOCKER"},
        {"id": 101, "name": "mercury", "kind": "qemu", "status": "stopped", "cpu": 0, "cpus": 4, "uptime": 0,
         "note": "WIN11 · REMOTE.DESKTOP"},
    ],
    "services": [
        {"name": "EUROPA", "role": "ADGUARD", "planet": "jupiter", "probe": {"state": "live", "ms": 10}},
        {"name": "IO", "role": "NGINX.PROXY", "planet": "jupiter", "probe": {"state": "down"}},
        {"name": "ADRASTEA", "role": "DIUN", "planet": "jupiter", "probe": {"state": "off"}},
    ],
}


def ntfy(*messages):
    return "\n".join(json.dumps(m) for m in messages).encode()


class Fake:
    def __init__(self):
        self.calls = []
        self.alerts = ntfy({"id": "a1", "event": "open"},
                           {"id": "a2", "event": "message", "time": NOW - 3600, "title": "Io Down [Uptime-Kuma]",
                            "message": "timeout of 48000ms exceeded", "priority": 5},
                           {"id": "a3", "event": "message", "time": NOW - 600, "title": "Io Up [Uptime-Kuma]",
                            "message": "200 - OK", "priority": 5})
        self.updates = ntfy({"id": "u1", "event": "message", "time": NOW - 7200,
                             "title": "docker.io/amir20/dozzle:latest has been updated", "message": "Docker tag x"})

    def __call__(self, url):
        self.calls.append(url)
        if url == homelab.SNAPSHOT_URL:
            return json.dumps(SNAPSHOT).encode()
        if "/sol-alerts/" in url:
            return self.alerts
        if "/sol-updates/" in url:
            return self.updates
        raise AssertionError(url)


def lab(store):
    fake = Fake()
    return Homelab(store.db, ZoneInfo("Europe/Brussels"), fetch=fake), fake


def test_status_reads_like_the_dashboard(store):
    h, fake = lab(store)
    text = h.status()
    assert "as Orrery Home saw it at 23:07" in text
    assert "- sol (Proxmox host): online (CPU 1% of 8), up 7h 52m" in text
    assert "- jupiter (docker), VM 100: running (CPU 1% of 4, memory 50%), up 3d 2h" in text
    assert "- mercury (win11 · remote.desktop), VM 101: stopped" in text and "up 0m" not in text
    assert "Europa (adguard) on jupiter: up (10 ms)" in text and "Io (nginx proxy) on jupiter: DOWN" in text
    assert "Adrastea (diun) on jupiter: not probed" in text
    assert "can't see everything right now: kuma (off), portainer (nosignal)" in text
    h.status()
    assert fake.calls.count(homelab.SNAPSHOT_URL) == 1           # cached for a minute


def test_unreachable_orrery_is_said_plainly(store):
    h = Homelab(store.db, ZoneInfo("Europe/Brussels"), fetch=lambda url: (_ for _ in ()).throw(OSError("no route")))
    assert "can't be reached right now (OSError)" in h.status()


def test_alerts_are_kept_beyond_thebes_cache(store):
    h, fake = lab(store)
    assert h.sync() == 3 and h.sync() == 0                        # each event kept once; "open" ignored
    fake.alerts = fake.updates = b""                              # Thebe forgot them
    text = h.events(1, "alert")
    assert text.index("Io Down") < text.index("Io Up") and "timeout of 48000ms" in text
    assert "dozzle" not in text
    assert "dozzle:latest has been updated" in h.events(1, "update")
    store.db.execute("UPDATE homelab_events SET at = at - 5 * 86400")
    assert h.events(1, "alert").startswith("No alerts") and "Io Down" in h.events(7, "alert")


def test_history_still_answers_when_thebe_is_down(store):
    h, fake = lab(store)
    h.sync()
    h.fetch = lambda url: (_ for _ in ()).throw(OSError("down"))
    assert "Io Down" in h.events(1)


def test_tool(memory, store):
    h, _ = lab(store)
    out = run_tool(memory, "homelab", {"view": "status"}, 1, homelab=h)
    assert not out.is_error and "jupiter" in out.result and out.event["query"] == "home lab: status"
    assert "Io Up" in run_tool(memory, "homelab", {"view": "alerts", "days": 99}, 1, homelab=h).result
    assert run_tool(memory, "homelab", {"view": "restart"}, 1, homelab=h).is_error
    assert run_tool(memory, "homelab", {"view": "status"}, 1).is_error   # not connected
