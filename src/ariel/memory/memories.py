"""Miranda's memories: typed, sourced, dated facts with hybrid search (architecture §3).

Changes in Boris's life never overwrite: a replaced memory gets an end date and a link to its successor.
Corrections (a memory that was simply wrong) are edits. Delete means delete: the row and its search
entries go, and the audit log keeps only that a deletion happened.

Lifecycle: proposed → active (approved) or rejected; active → superseded (replaced by a newer memory).
"""

import json
import logging
import sqlite3
import struct
import time
from datetime import datetime

from ariel.memory.embed import DIMENSIONS, Embedder

log = logging.getLogger(__name__)

KINDS = ("episodic", "semantic", "procedural")
STABILITIES = ("core", "stable", "volatile")
SENSITIVITIES = ("normal", "personal", "private", "sealed")
STATUSES = ("proposed", "active", "superseded", "rejected")
TRAVELS = ("normal", "personal", "private")  # recalled into a turn when relevant (D3); sealed never
PROFILE_TRAVELS = ("normal", "personal")      # always in the prompt, whatever the topic
EDITABLE = ("content", "kind", "stability", "sensitivity", "tags")

# Cosine-distance cutoffs, measured with bench/effort.py on embeddinggemma (2026-12-19): right answers
# median 0.486, worst 0.642; wrong answers closest 0.541, 5th percentile 0.723.
RECALL_DISTANCE = 0.68  # the recall tool: Ariel is searching on purpose, find everything plausible
AUTO_DISTANCE = 0.60    # automatic recall into the turn note: strict, no noise in the prompt


def sql_in(values: tuple[str, ...]) -> str:
    """An SQL IN list from fixed internal constants (never user input)."""
    assert all(v.isalpha() for v in values)
    return "(" + ", ".join(f"'{v}'" for v in values) + ")"


SCHEMA = f"""
CREATE TABLE IF NOT EXISTS memories (
    id            INTEGER PRIMARY KEY,
    kind          TEXT NOT NULL CHECK (kind IN {sql_in(KINDS)}),
    content       TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'active' CHECK (status IN {sql_in(STATUSES)}),
    stability     TEXT NOT NULL DEFAULT 'stable' CHECK (stability IN {sql_in(STABILITIES)}),
    sensitivity   TEXT NOT NULL DEFAULT 'normal' CHECK (sensitivity IN {sql_in(SENSITIVITIES)}),
    tags          TEXT NOT NULL DEFAULT '[]',  -- JSON list, e.g. ["work"]
    source        TEXT NOT NULL,               -- 'manual', 'conversation:12', 'reflection:conversation:12'
    confidence    REAL NOT NULL DEFAULT 1.0,
    confirmed     INTEGER NOT NULL DEFAULT 0,
    valid_from    REAL NOT NULL,
    valid_to      REAL,
    superseded_by INTEGER REFERENCES memories(id) ON DELETE SET NULL,
    created_at    REAL NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
    content, content='memories', content_rowid='id', tokenize='unicode61 remove_diacritics 2'
);
CREATE TRIGGER IF NOT EXISTS memories_ai AFTER INSERT ON memories BEGIN
    INSERT INTO memories_fts (rowid, content) VALUES (new.id, new.content);
END;
CREATE TRIGGER IF NOT EXISTS memories_ad AFTER DELETE ON memories BEGIN
    INSERT INTO memories_fts (memories_fts, rowid, content) VALUES ('delete', old.id, old.content);
END;
CREATE TRIGGER IF NOT EXISTS memories_au AFTER UPDATE OF content ON memories BEGIN
    INSERT INTO memories_fts (memories_fts, rowid, content) VALUES ('delete', old.id, old.content);
    INSERT INTO memories_fts (rowid, content) VALUES (new.id, new.content);
END;
CREATE TABLE IF NOT EXISTS reviews (
    id          INTEGER PRIMARY KEY,
    kind        TEXT NOT NULL,   -- contradiction, stale, unclear (from the nightly consolidation)
    memory_ids  TEXT NOT NULL,   -- JSON list
    note        TEXT NOT NULL,
    created_at  REAL NOT NULL,
    resolved_at REAL
);
CREATE TABLE IF NOT EXISTS memory_events (
    id        INTEGER PRIMARY KEY,
    memory_id INTEGER NOT NULL,  -- no foreign key: the event outlives a deleted memory
    action    TEXT NOT NULL,     -- created, proposed, approved, rejected, confirmed, edited, merged, superseded, deleted
    detail    TEXT,              -- JSON; never the content of a deleted memory
    at        REAL NOT NULL
);
"""
VEC_SCHEMA = f"""
CREATE VIRTUAL TABLE IF NOT EXISTS memories_vec USING vec0(
    embedding float[{DIMENSIONS}] distance_metric=cosine
);
"""
# Columns added after M2, applied to existing databases.
MIGRATIONS = [
    ("replaces", "INTEGER"),  # for a proposed memory: what it will supersede once approved
    ("evidence", "TEXT"),     # Boris's words it came from
]


class Memory:
    def __init__(self, db: sqlite3.Connection, embedder: Embedder | None, vector: bool = True):
        self.db, self.embedder = db, embedder
        self.vector = vector
        db.executescript(SCHEMA)
        columns = {r["name"] for r in db.execute("PRAGMA table_info(memories)")}
        for column, kind in MIGRATIONS:
            if column not in columns:
                db.execute(f"ALTER TABLE memories ADD COLUMN {column} {kind}")
        if vector:
            db.executescript(VEC_SCHEMA)

    # writing

    def add(self, content: str, kind: str = "semantic", stability: str = "stable",
            sensitivity: str = "normal", tags: list[str] | None = None, source: str = "manual",
            replaces: int | None = None, confidence: float = 1.0, confirmed: bool = True,
            status: str = "active", evidence: str | None = None, at: float | None = None) -> int:
        """Add a memory. Active with `replaces`: the old one is superseded now. Proposed: on approval.
        `at`: when it became true, if not now (an episode starts when its conversation did)."""
        content = content.strip()
        if not content:
            raise ValueError("empty memory")
        if status not in ("active", "proposed"):
            raise ValueError(f"a new memory can't be {status}")
        if replaces is not None:
            old = self.get(replaces)
            if not old or old["status"] != "active":
                raise ValueError(f"no active memory m{replaces} to replace")
        now = time.time()
        vector = self._embed_document(content)
        with self.db:
            self.db.execute("BEGIN")
            mid = self.db.execute(
                "INSERT INTO memories (kind, content, status, stability, sensitivity, tags, source, confidence,"
                " confirmed, valid_from, created_at, replaces, evidence) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (kind, content, status, stability, sensitivity, json.dumps(sorted(set(tags or []))), source,
                 confidence, int(confirmed), at or now, now, replaces, evidence),
            ).lastrowid
            if vector is not None:
                self.db.execute("INSERT INTO memories_vec (rowid, embedding) VALUES (?, ?)",
                                (mid, pack(vector)))
            self._event(mid, "created" if status == "active" else "proposed",
                        {"source": source, "replaces": replaces})
            if status == "active" and replaces is not None:
                self._supersede(replaces, mid, now)
        return mid

    def approve(self, mid: int) -> bool:
        m = self.get(mid)
        if not m or m["status"] != "proposed":
            return False
        now = time.time()
        with self.db:
            self.db.execute("BEGIN")
            self.db.execute("UPDATE memories SET status = 'active', confirmed = 1, valid_from = ? WHERE id = ?",
                            (now, mid))
            self._event(mid, "approved", None)
            target = self.get(m["replaces"]) if m["replaces"] else None
            if target and target["status"] == "active":
                self._supersede(target["id"], mid, now)
        return True

    def reject(self, mid: int) -> bool:
        """Rejected memories stay (so reflection never proposes them again) but are never used."""
        with self.db:
            self.db.execute("BEGIN")
            done = self.db.execute("UPDATE memories SET status = 'rejected' WHERE id = ? AND status = 'proposed'",
                                   (mid,)).rowcount
            if done:
                self._event(mid, "rejected", None)
        return bool(done)

    def confirm(self, mid: int) -> bool:
        """Boris said it again: more certain, no new memory."""
        with self.db:
            self.db.execute("BEGIN")
            done = self.db.execute(
                "UPDATE memories SET confirmed = 1, confidence = MAX(confidence, 0.95)"
                " WHERE id = ? AND status = 'active'", (mid,)).rowcount
            if done:
                self._event(mid, "confirmed", None)
        return bool(done)

    def edit(self, mid: int, **fields) -> bool:
        """Correct a memory in place (it was wrong, not out of date). Logs which fields changed."""
        changes = {k: v for k, v in fields.items() if k in EDITABLE and v is not None}
        if not changes or not self.get(mid):
            return False
        if "content" in changes:
            changes["content"] = changes["content"].strip()
            if not changes["content"]:
                raise ValueError("empty memory")
        if "tags" in changes:
            changes["tags"] = json.dumps(sorted(set(changes["tags"])))
        vector = self._embed_document(changes["content"]) if "content" in changes else None
        with self.db:
            self.db.execute("BEGIN")
            sets = ", ".join(f"{k} = ?" for k in changes)
            self.db.execute(f"UPDATE memories SET {sets}, confirmed = 1 WHERE id = ?", (*changes.values(), mid))
            if vector is not None:
                self.db.execute("DELETE FROM memories_vec WHERE rowid = ?", (mid,))
                self.db.execute("INSERT INTO memories_vec (rowid, embedding) VALUES (?, ?)", (mid, pack(vector)))
            self._event(mid, "edited", {"fields": sorted(changes)})
        return True

    def merge(self, keep: int, duplicate: int) -> bool:
        """A duplicate found by the nightly consolidation becomes history of the memory kept."""
        a, b = self.get(keep), self.get(duplicate)
        if not (a and b and keep != duplicate and a["status"] == b["status"] == "active"
                and a["kind"] == b["kind"]):
            return False
        with self.db:
            self.db.execute("BEGIN")
            self._supersede(duplicate, keep, time.time())
            self._event(keep, "merged", {"duplicate": duplicate})
        return True

    def add_review(self, kind: str, memory_ids: list[int], note: str) -> int | None:
        """Flag memories for Boris to look at; skipped if an open review already covers the same ids."""
        ids = sorted(set(memory_ids))
        if not ids or any(self.get(i) is None for i in ids):
            return None
        for r in self.open_reviews():
            if r["memory_ids"] == ids:
                return None
        return self.db.execute(
            "INSERT INTO reviews (kind, memory_ids, note, created_at) VALUES (?, ?, ?, ?)",
            (kind, json.dumps(ids), note, time.time())).lastrowid

    def open_reviews(self) -> list[dict]:
        rows = self.db.execute("SELECT * FROM reviews WHERE resolved_at IS NULL ORDER BY id")
        reviews = [{**dict(r), "memory_ids": json.loads(r["memory_ids"])} for r in rows]
        for r in reviews:
            r["memories"] = [m for i in r["memory_ids"] if (m := self.get(i))]
        return reviews

    def resolve_review(self, rid: int) -> bool:
        return bool(self.db.execute("UPDATE reviews SET resolved_at = ? WHERE id = ? AND resolved_at IS NULL",
                                    (time.time(), rid)).rowcount)

    def delete(self, mid: int) -> bool:
        with self.db:
            self.db.execute("BEGIN")
            gone = self.db.execute("DELETE FROM memories WHERE id = ?", (mid,)).rowcount
            if self.vector:
                self.db.execute("DELETE FROM memories_vec WHERE rowid = ?", (mid,))
            if gone:
                self._event(mid, "deleted", None)
        return bool(gone)

    def reindex(self) -> int:
        """Embed memories that have no vector yet (e.g. added while Ollama was down)."""
        if not self.vector:
            return 0
        rows = self.db.execute(
            "SELECT id, content FROM memories WHERE id NOT IN (SELECT rowid FROM memories_vec)").fetchall()
        for row in rows:
            vector = self._embed_document(row["content"])
            if vector is not None:
                self.db.execute("INSERT INTO memories_vec (rowid, embedding) VALUES (?, ?)",
                                (row["id"], pack(vector)))
        return len(rows)

    # reading

    def get(self, mid: int) -> dict | None:
        row = self.db.execute("SELECT * FROM memories WHERE id = ?", (mid,)).fetchone()
        return as_dict(row) if row else None

    def all(self, include_past: bool = False, statuses: tuple[str, ...] | None = None) -> list[dict]:
        statuses = statuses or (("active", "superseded") if include_past else ("active",))
        return [as_dict(r) for r in self.db.execute(
            f"SELECT * FROM memories WHERE status IN {sql_in(statuses)} ORDER BY id")]

    def profile(self) -> list[dict]:
        """Lasting facts always in the prompt: core facts and behaviour rules that may travel."""
        rows = self.db.execute(
            f"SELECT * FROM memories WHERE status = 'active' AND (stability = 'core' OR kind = 'procedural')"
            f" AND sensitivity IN {sql_in(PROFILE_TRAVELS)} ORDER BY kind DESC, id")
        return [as_dict(r) for r in rows]

    def episodes(self, start: float, end: float, travels: tuple[str, ...] = TRAVELS) -> list[dict]:
        """Conversation episodes that started in [start, end), oldest first."""
        rows = self.db.execute(
            f"SELECT * FROM memories WHERE kind = 'episodic' AND status = 'active' AND source LIKE 'episode:%'"
            f" AND valid_from >= ? AND valid_from < ? AND sensitivity IN {sql_in(travels)} ORDER BY valid_from",
            (start, end))
        return [as_dict(r) for r in rows]

    def recent_episodes(self, n: int = 3) -> list[dict]:
        rows = self.db.execute(
            f"SELECT * FROM memories WHERE kind = 'episodic' AND status = 'active' AND source LIKE 'episode:%'"
            f" AND sensitivity IN {sql_in(PROFILE_TRAVELS)} ORDER BY valid_from DESC LIMIT ?", (n,))
        return [as_dict(r) for r in reversed(rows.fetchall())]

    def feed(self, limit: int = 50) -> list[dict]:
        """What happened to memory recently, newest first, for the Learned page."""
        rows = self.db.execute(
            "SELECT e.memory_id, e.action, e.detail, e.at, m.content, m.status, m.source"
            " FROM memory_events e LEFT JOIN memories m ON m.id = e.memory_id ORDER BY e.id DESC LIMIT ?",
            (limit,))
        return [{**dict(r), "detail": json.loads(r["detail"]) if r["detail"] else None} for r in rows]

    def search(self, query: str, k: int = 6, include_past: bool = False,
               travels: tuple[str, ...] = TRAVELS, max_distance: float = RECALL_DISTANCE,
               statuses: tuple[str, ...] | None = None) -> list[dict]:
        """Hybrid search: keywords (FTS5) and meaning (vectors), merged by reciprocal rank fusion."""
        statuses = statuses or (("active", "superseded") if include_past else ("active",))
        allowed = f"m.status IN {sql_in(statuses)} AND m.sensitivity IN {sql_in(travels)}"
        ranks: dict[int, float] = {}

        terms = " OR ".join(f'"{w}"' for w in query.replace('"', " ").split() if len(w) > 2)
        if terms:
            rows = self.db.execute(
                f"SELECT m.id FROM memories_fts JOIN memories m ON m.id = memories_fts.rowid"
                f" WHERE memories_fts MATCH ? AND {allowed} ORDER BY memories_fts.rank LIMIT 20", (terms,))
            for i, row in enumerate(rows):
                ranks[row["id"]] = ranks.get(row["id"], 0) + 1 / (60 + i)

        vector = self._embed_query(query)
        if vector is not None:
            rows = self.db.execute(
                f"SELECT v.rowid AS id, v.distance FROM memories_vec v JOIN memories m ON m.id = v.rowid"
                f" WHERE v.embedding MATCH ? AND k = 40 AND {allowed} ORDER BY v.distance",
                (pack(vector),))
            for i, row in enumerate(r for r in rows if r["distance"] <= max_distance):
                ranks[row["id"]] = ranks.get(row["id"], 0) + 1 / (60 + i)

        best = sorted(ranks, key=ranks.get, reverse=True)[:k]
        return [self.get(mid) for mid in best]

    # helpers

    def _supersede(self, old: int, new: int, now: float) -> None:
        self.db.execute("UPDATE memories SET status = 'superseded', valid_to = ?, superseded_by = ?"
                        " WHERE id = ? AND status = 'active'", (now, new, old))
        self._event(old, "superseded", {"by": new})

    def _embed_document(self, text: str) -> list[float] | None:
        return self._safe(lambda: self.embedder.document(text))

    def _embed_query(self, text: str) -> list[float] | None:
        return self._safe(lambda: self.embedder.query(text))

    def _safe(self, fn):
        if not (self.vector and self.embedder):
            return None
        try:
            return fn()
        except OSError as e:  # Ollama down: keyword search still works, reindex later
            log.warning("embedding unavailable: %s", e)
            return None

    def _event(self, mid: int, action: str, detail: dict | None) -> None:
        self.db.execute("INSERT INTO memory_events (memory_id, action, detail, at) VALUES (?, ?, ?, ?)",
                        (mid, action, json.dumps(detail) if detail else None, time.time()))


def pack(vector: list[float]) -> bytes:
    return struct.pack(f"{len(vector)}f", *vector)


def as_dict(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["tags"] = json.loads(d["tags"])
    return d


def describe(m: dict) -> str:
    """One line for the prompt: '[m12] Boris works at X. (since Mar 2026)'."""
    when = f"since {month(m['valid_from'])}"
    if m["valid_to"]:
        when = f"{month(m['valid_from'])} – {month(m['valid_to'])}, no longer true"
    extra = f"; {m['sensitivity']}" if m["sensitivity"] in ("private", "sealed") else ""
    if m["status"] == "proposed":
        extra += "; awaiting Boris's approval"
    elif m["status"] == "rejected":
        extra += "; rejected by Boris, don't propose again"
    return f"[m{m['id']}] {m['content']} ({when}{extra})"


def month(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%b %Y")
