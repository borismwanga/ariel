"""Projects and tasks (V1): Boris's work and personal projects, their tasks, and a log of what happened.

Ariel keeps them up to date through her tools as Boris talks; Boris sees and edits them on /work. Each
new conversation starts with a summary of active projects and what's due, so Ariel never needs Boris to
re-explain what's in progress. Dates are local ISO dates ("2026-12-23").
"""

import sqlite3
import time
from datetime import date

PROJECT_STATUSES = ("active", "paused", "done", "dropped")
TASK_STATUSES = ("open", "done", "dropped")
PRIORITIES = ("high", "normal", "low")
LOG_KINDS = ("created", "status", "progress", "decision", "blocker", "note", "task")
PROJECT_FIELDS = ("name", "description", "area", "status", "focus", "next_step", "blockers", "due")
TASK_FIELDS = ("title", "project_id", "status", "priority", "due", "notes")

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE COLLATE NOCASE,
    description TEXT NOT NULL DEFAULT '',
    area        TEXT NOT NULL DEFAULT '',        -- work, personal, homelab, …
    status      TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused', 'done', 'dropped')),
    focus       INTEGER NOT NULL DEFAULT 0,      -- one of this week's priorities
    next_step   TEXT NOT NULL DEFAULT '',
    blockers    TEXT NOT NULL DEFAULT '',
    due         TEXT,                            -- ISO date
    created_at  REAL NOT NULL,
    updated_at  REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS tasks (
    id          INTEGER PRIMARY KEY,
    project_id  INTEGER REFERENCES projects(id) ON DELETE SET NULL,
    title       TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'done', 'dropped')),
    priority    TEXT NOT NULL DEFAULT 'normal' CHECK (priority IN ('high', 'normal', 'low')),
    due         TEXT,
    notes       TEXT NOT NULL DEFAULT '',
    source      TEXT NOT NULL DEFAULT 'manual',
    created_at  REAL NOT NULL,
    done_at     REAL
);
CREATE INDEX IF NOT EXISTS tasks_open ON tasks (status, due);
CREATE TABLE IF NOT EXISTS project_log (
    id          INTEGER PRIMARY KEY,
    project_id  INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL,                   -- created, status, progress, decision, blocker, note, task
    text        TEXT NOT NULL,
    source      TEXT,
    at          REAL NOT NULL
);
"""


class WorkError(ValueError):
    """Bad input from Ariel or the page; the message says what to fix."""


def iso(value) -> str | None:
    """'' or None → None; otherwise a valid ISO date string."""
    if value in (None, ""):
        return None
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError:
        raise WorkError(f"'{value}' is not a date like 2026-12-23") from None


class Work:
    def __init__(self, db: sqlite3.Connection):
        self.db = db
        db.executescript(SCHEMA)

    # projects

    def create_project(self, name: str, source: str = "manual", **fields) -> int:
        name = (name or "").strip()
        if not name:
            raise WorkError("a project needs a name")
        if self.find_project(name, exact=True):
            raise WorkError(f"a project called '{name}' already exists")
        values = self._project_values(fields)
        now = time.time()
        with self.db:
            self.db.execute("BEGIN")
            pid = self.db.execute(
                f"INSERT INTO projects (name, created_at, updated_at{''.join(', ' + k for k in values)})"
                f" VALUES (?, ?, ?{', ?' * len(values)})", (name, now, now, *values.values())).lastrowid
            self._log(pid, "created", values.get("description") or name, source)
        return pid

    def update_project(self, pid: int, source: str = "manual", note: str = "", note_kind: str = "progress",
                       **fields) -> dict:
        old = self.project(pid)
        if not old:
            raise WorkError(f"no project #{pid}")
        if "name" in fields and fields["name"]:
            other = self.find_project(fields["name"], exact=True)
            if other and other["id"] != pid:
                raise WorkError(f"a project called '{fields['name']}' already exists")
        values = self._project_values(fields)
        if note_kind not in LOG_KINDS:
            raise WorkError(f"log kind must be one of {', '.join(LOG_KINDS)}")
        with self.db:
            self.db.execute("BEGIN")
            if values:
                sets = ", ".join(f"{k} = ?" for k in values)
                self.db.execute(f"UPDATE projects SET {sets}, updated_at = ? WHERE id = ?",
                                (*values.values(), time.time(), pid))
            if "status" in values and values["status"] != old["status"]:
                self._log(pid, "status", f"{old['status']} → {values['status']}", source)
            if values.get("blockers") and values["blockers"] != old["blockers"]:
                self._log(pid, "blocker", values["blockers"], source)
            if values.get("next_step") and values["next_step"] != old["next_step"]:
                self._log(pid, "note", f"next step: {values['next_step']}", source)
            if note.strip():
                self._log(pid, note_kind, note.strip(), source)
                self.db.execute("UPDATE projects SET updated_at = ? WHERE id = ?", (time.time(), pid))
        return self.project(pid)

    def delete_project(self, pid: int) -> bool:
        return bool(self.db.execute("DELETE FROM projects WHERE id = ?", (pid,)).rowcount)

    def project(self, pid: int) -> dict | None:
        row = self.db.execute("SELECT * FROM projects WHERE id = ?", (pid,)).fetchone()
        return dict(row) if row else None

    def find_project(self, ref, exact: bool = False) -> dict | None:
        """By id, exact name, or (unless exact) a unique part of the name."""
        if isinstance(ref, int) or (isinstance(ref, str) and ref.strip().isdigit()):
            return self.project(int(ref))
        ref = str(ref or "").strip()
        if not ref:
            return None
        row = self.db.execute("SELECT * FROM projects WHERE name = ? COLLATE NOCASE", (ref,)).fetchone()
        if row or exact:
            return dict(row) if row else None
        rows = self.db.execute("SELECT * FROM projects WHERE name LIKE ? COLLATE NOCASE",
                               (f"%{ref}%",)).fetchall()
        return dict(rows[0]) if len(rows) == 1 else None

    def projects(self, statuses: tuple[str, ...] = ("active", "paused")) -> list[dict]:
        marks = ", ".join("?" * len(statuses))
        rows = self.db.execute(
            f"SELECT p.*, (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id AND t.status = 'open') AS open_tasks"
            f" FROM projects p WHERE p.status IN ({marks})"
            f" ORDER BY p.focus DESC, p.status = 'paused', p.updated_at DESC", statuses)
        return [dict(r) for r in rows]

    def log(self, pid: int, limit: int = 15) -> list[dict]:
        rows = self.db.execute("SELECT * FROM project_log WHERE project_id = ? ORDER BY id DESC LIMIT ?",
                               (pid, limit))
        return [dict(r) for r in rows]

    # tasks

    def add_task(self, title: str, project=None, source: str = "manual", **fields) -> int:
        title = (title or "").strip()
        if not title:
            raise WorkError("a task needs a title")
        values = self._task_values({**fields, "project": project})
        values.pop("status", None)
        with self.db:
            self.db.execute("BEGIN")
            tid = self.db.execute(
                f"INSERT INTO tasks (title, source, created_at{''.join(', ' + k for k in values)})"
                f" VALUES (?, ?, ?{', ?' * len(values)})", (title, source, time.time(), *values.values())).lastrowid
            if values.get("project_id"):
                self._log(values["project_id"], "task", f"new task #{tid}: {title}", source)
        return tid

    def update_task(self, tid: int, source: str = "manual", **fields) -> dict:
        old = self.task(tid)
        if not old:
            raise WorkError(f"no task #{tid}")
        values = self._task_values(fields)
        if not values:
            return old
        if "status" in values:
            values["done_at"] = time.time() if values["status"] == "done" else None
        with self.db:
            self.db.execute("BEGIN")
            sets = ", ".join(f"{k} = ?" for k in values)
            self.db.execute(f"UPDATE tasks SET {sets} WHERE id = ?", (*values.values(), tid))
            pid = values.get("project_id", old["project_id"])
            if pid and values.get("status") and values["status"] != old["status"]:
                word = {"done": "done", "dropped": "dropped", "open": "reopened"}[values["status"]]
                self._log(pid, "task", f"task #{tid} {word}: {old['title']}", source)
        return self.task(tid)

    def delete_task(self, tid: int) -> bool:
        return bool(self.db.execute("DELETE FROM tasks WHERE id = ?", (tid,)).rowcount)

    def task(self, tid: int) -> dict | None:
        row = self.db.execute(
            "SELECT t.*, p.name AS project FROM tasks t LEFT JOIN projects p ON p.id = t.project_id WHERE t.id = ?",
            (tid,)).fetchone()
        return dict(row) if row else None

    def tasks(self, project_id: int | None = None, status: str = "open", due_before: str | None = None,
              limit: int = 100) -> list[dict]:
        where, args = ["t.status = ?"], [status]
        if project_id is not None:
            where.append("t.project_id = ?"); args.append(project_id)
        if due_before:
            where.append("t.due IS NOT NULL AND t.due <= ?"); args.append(iso(due_before))
        rows = self.db.execute(
            "SELECT t.*, p.name AS project FROM tasks t LEFT JOIN projects p ON p.id = t.project_id"
            f" WHERE {' AND '.join(where)}"
            " ORDER BY t.due IS NULL, t.due, CASE t.priority WHEN 'high' THEN 0 WHEN 'normal' THEN 1 ELSE 2 END, t.id"
            " LIMIT ?", (*args, limit))
        return [dict(r) for r in rows]

    def done_recently(self, project_id: int, limit: int = 10) -> list[dict]:
        rows = self.db.execute("SELECT * FROM tasks WHERE project_id = ? AND status = 'done'"
                               " ORDER BY done_at DESC LIMIT ?", (project_id, limit))
        return [dict(r) for r in rows]

    # text for Ariel

    def summary(self, today: date) -> str:
        """For the system prompt at the start of a conversation: active projects and what's due."""
        lines = ["# Boris's projects and tasks", "",
                 "As they stood when this conversation started. Keep them up to date with the project and task tools."]
        projects = self.projects()
        if not projects and not self.tasks(limit=1):
            return "\n".join(lines + ["", "Nothing tracked yet."])
        for p in projects:
            lines.append("- " + describe_project(p, today))
        soon = self.tasks(due_before=date.fromordinal(today.toordinal() + 7).isoformat(), limit=20)
        if soon:
            lines += ["", "Due within a week:"] + [f"- {describe_task(t, today)}" for t in soon]
        loose = [t for t in self.tasks(limit=30) if not t["project_id"] and not t["due"]][:10]
        if loose:
            lines += ["", "Other open tasks:"] + [f"- {describe_task(t, today)}" for t in loose]
        return "\n".join(lines)

    # helpers

    def _project_values(self, fields: dict) -> dict:
        values = {}
        for k, v in fields.items():
            if k not in PROJECT_FIELDS or v is None:
                continue
            if k == "status" and v not in PROJECT_STATUSES:
                raise WorkError(f"project status must be one of {', '.join(PROJECT_STATUSES)}")
            if k == "due":
                v = iso(v)
            elif k == "focus":
                v = int(bool(v))
            elif isinstance(v, str):
                v = v.strip()
            values[k] = v
        return values

    def _task_values(self, fields: dict) -> dict:
        values = {}
        for k, v in fields.items():
            if k == "project":
                if v in (None, ""):
                    continue
                p = self.find_project(v)
                if not p:
                    raise WorkError(f"no project matches '{v}'")
                values["project_id"] = p["id"]
                continue
            if k not in TASK_FIELDS or v is None:
                continue
            if k == "status" and v not in TASK_STATUSES:
                raise WorkError(f"task status must be one of {', '.join(TASK_STATUSES)}")
            if k == "priority" and v not in PRIORITIES:
                raise WorkError(f"priority must be one of {', '.join(PRIORITIES)}")
            if k == "due":
                v = iso(v)
            elif isinstance(v, str):
                v = v.strip()
            values[k] = v
        return values

    def _log(self, pid: int, kind: str, text: str, source: str | None) -> None:
        self.db.execute("INSERT INTO project_log (project_id, kind, text, source, at) VALUES (?, ?, ?, ?, ?)",
                        (pid, kind, text, source, time.time()))


def when(due: str | None, today: date) -> str:
    if not due:
        return ""
    days = (date.fromisoformat(due) - today).days
    rel = ("today" if days == 0 else "tomorrow" if days == 1 else "yesterday" if days == -1
           else f"in {days} days" if days > 0 else f"{-days} days overdue")
    return f"due {due} ({rel})"


def describe_project(p: dict, today: date) -> str:
    bits = [f"[p{p['id']}] {p['name']}"]
    bits.append(p["status"] + (", this week's focus" if p["focus"] else "") + (f", {p['area']}" if p["area"] else ""))
    if p.get("next_step"):
        bits.append(f"next: {p['next_step']}")
    if p.get("blockers"):
        bits.append(f"blocked by: {p['blockers']}")
    if p.get("due"):
        bits.append(when(p["due"], today))
    if p.get("open_tasks"):
        bits.append(f"{p['open_tasks']} open task{'s' if p['open_tasks'] != 1 else ''}")
    return " · ".join(bits)


def describe_task(t: dict, today: date) -> str:
    bits = [f"[t{t['id']}] {t['title']}"]
    if t.get("project"):
        bits.append(t["project"])
    if t["priority"] != "normal":
        bits.append(f"{t['priority']} priority")
    if t.get("due"):
        bits.append(when(t["due"], today))
    if t["status"] != "open":
        bits.append(t["status"])
    return " · ".join(bits)
