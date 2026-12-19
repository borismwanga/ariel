"""The nightly job (`ariel nightly`, run by launchd at 03:30): episodes, backup, consolidation.

Each step runs even if an earlier one failed; any failure is pushed to Boris's phone through Thebe (ntfy).

Backups are encrypted on Uranus with `age` to Boris's public key before they leave the machine; only
Boris holds the private key (not on Uranus). Sol receives them through a restricted SSH key whose only
possible command is storing one file (deploy/sol/ariel-backup-receive).
"""

import asyncio
import json
import logging
import os
import sqlite3
import subprocess
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from ariel.config import Settings, read_secret
from ariel.memory import consolidation
from ariel.memory.episodes import Episodes

log = logging.getLogger(__name__)

AGE = os.environ.get("ARIEL_AGE", "/opt/homebrew/bin/age")
BACKUP_TARGET = os.environ.get("ARIEL_BACKUP_TARGET", "root@192.168.1.45")
BACKUP_KEY = Path(os.environ.get("ARIEL_BACKUP_KEY", Path.home() / ".ssh" / "ariel_backup"))
NTFY = os.environ.get("ARIEL_NTFY", "http://192.168.1.41:8081/sol-alerts")
KEEP_LOCAL = 3


def snapshot(db_path: Path, out: Path) -> dict:
    """Consistent copy of the live database (SQLite online backup), integrity-checked."""
    out.parent.mkdir(parents=True, exist_ok=True)
    src, dst = sqlite3.connect(db_path), sqlite3.connect(out)
    with dst:
        src.backup(dst)
    check = dst.execute("PRAGMA integrity_check").fetchone()[0]
    memories = dst.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
    src.close()
    dst.close()
    if check != "ok":
        raise RuntimeError(f"backup integrity check failed: {check}")
    return {"memories": memories, "bytes": out.stat().st_size}


def backup(settings: Settings) -> dict:
    recipient = read_secret("backup-recipient")
    if not recipient:
        raise RuntimeError("no backup-recipient (age public key) in secrets.env")
    folder = settings.data_dir / "backups"
    stamp = datetime.now().strftime("%Y-%m-%d-%H%M")
    plain, sealed = folder / f"ariel-{stamp}.db", folder / f"ariel-{stamp}.db.age"
    try:
        info = snapshot(settings.db_path, plain)
        subprocess.run([AGE, "-r", recipient, "-o", str(sealed), str(plain)], check=True, capture_output=True)
    finally:
        plain.unlink(missing_ok=True)  # the unencrypted copy never stays on disk
    with sealed.open("rb") as f:
        sent = subprocess.run(["ssh", "-i", str(BACKUP_KEY), "-o", "BatchMode=yes", BACKUP_TARGET],
                              stdin=f, capture_output=True, text=True, timeout=300)
    if sent.returncode != 0:
        raise RuntimeError(f"upload to Sol failed: {sent.stderr.strip() or sent.stdout.strip()}")
    for old in sorted(folder.glob("ariel-*.db.age"))[:-KEEP_LOCAL]:
        old.unlink()
    return {**info, "file": sealed.name, "sol": sent.stdout.strip()}


def notify(title: str, message: str) -> None:
    try:
        req = urllib.request.Request(NTFY, message.encode(), {"Title": title, "Tags": "warning"})
        urllib.request.urlopen(req, timeout=10).close()
    except OSError as e:
        log.warning("ntfy unreachable: %s", e)


def run(settings: Settings, episodes: Episodes, memory) -> dict:
    state_file = settings.data_dir / "nightly.json"
    state = json.loads(state_file.read_text()) if state_file.exists() else {}
    report, failures = {"at": time.time()}, []

    try:
        report["episodes"] = asyncio.run(episodes.run_due())
    except Exception as e:
        failures.append(f"episodes: {e!r}")
    try:
        report["backup"] = backup(settings)
    except Exception as e:
        failures.append(f"backup: {e}")
    try:
        today = datetime.now(ZoneInfo(settings.timezone)).strftime("%A %d %B %Y")
        result = consolidation.run(memory, read_secret("anthropic-api-key"), today, state.get("pending_batch"))
        report["consolidation"] = result
        state["pending_batch"] = None if result["done"] else result["batch"]
        if result.get("error"):
            failures.append(f"consolidation: {result['error']}")
    except Exception as e:
        failures.append(f"consolidation: {e!r}")

    report["failures"] = failures
    state["last_run"] = report
    state_file.write_text(json.dumps(state, indent=2, default=str))
    if failures:
        notify("Ariel · nightly job", "\n".join(failures))
    return report
