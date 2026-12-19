"""SQLite store for conversations and login sessions (memories live in memories.py, same database).

Messages are append-only and stored exactly as sent to / received from the API (including thinking
blocks), because the current Claude models check that earlier turns are unchanged. For the same reason
each conversation keeps the system prompt it started with.
"""

import json
import logging
import secrets
import sqlite3
import time
from pathlib import Path

log = logging.getLogger(__name__)

SESSION_TTL = 30 * 24 * 3600

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id         INTEGER PRIMARY KEY,
    started_at REAL NOT NULL,
    last_at    REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id              INTEGER PRIMARY KEY,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id),
    role            TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    content         TEXT NOT NULL,  -- JSON: a string, or the API's content blocks
    model           TEXT,
    usage           TEXT,           -- JSON usage object for assistant turns
    created_at      REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS messages_by_conversation ON messages (conversation_id, id);
CREATE TABLE IF NOT EXISTS sessions (
    token      TEXT PRIMARY KEY,
    created_at REAL NOT NULL
);
"""
# Columns added after M1, applied to existing databases.
MIGRATIONS = [
    ("conversations", "system", "TEXT"),  # JSON system blocks, frozen when the conversation starts
    ("messages", "extra", "TEXT"),        # JSON extra message fields, e.g. {"output_config": {...}}
    ("conversations", "summarized_until", "INTEGER"),  # last message id covered by an episode (M4)
]


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.vector = load_sqlite_vec(self.db)
        self.db.execute("PRAGMA journal_mode = WAL")
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(SCHEMA)
        for table, column, kind in MIGRATIONS:
            columns = {r["name"] for r in self.db.execute(f"PRAGMA table_info({table})")}
            if column not in columns:
                self.db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")

    # conversations

    def new_conversation(self) -> int:
        now = time.time()
        return self.db.execute(
            "INSERT INTO conversations (started_at, last_at) VALUES (?, ?)", (now, now)
        ).lastrowid

    def current_conversation(self) -> int:
        row = self.db.execute("SELECT id FROM conversations ORDER BY last_at DESC, id DESC LIMIT 1").fetchone()
        return row["id"] if row else self.new_conversation()

    def system(self, conversation_id: int) -> list[dict] | None:
        row = self.db.execute("SELECT system FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
        return json.loads(row["system"]) if row and row["system"] else None

    def freeze_system(self, conversation_id: int, blocks: list[dict]) -> None:
        self.db.execute("UPDATE conversations SET system = ? WHERE id = ? AND system IS NULL",
                        (json.dumps(blocks, ensure_ascii=False), conversation_id))

    def append_turn(self, conversation_id: int, messages: list[dict]) -> None:
        """Append one complete turn (user, system notes, assistant, tool rounds) atomically.

        Each message is an API message ({"role", "content", ...extra fields}) plus optional
        bookkeeping keys "model" and "usage", which are stored but never sent back.
        """
        now = time.time()
        with self.db:
            self.db.execute("BEGIN")
            for m in messages:
                extra = {k: v for k, v in m.items() if k not in ("role", "content", "model", "usage")}
                self.db.execute(
                    "INSERT INTO messages (conversation_id, role, content, extra, model, usage, created_at)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (conversation_id, m["role"], json.dumps(m["content"], ensure_ascii=False),
                     json.dumps(extra) if extra else None, m.get("model"),
                     json.dumps(m["usage"]) if m.get("usage") else None, now),
                )
            self.db.execute("UPDATE conversations SET last_at = ? WHERE id = ?", (now, conversation_id))

    def api_messages(self, conversation_id: int) -> list[dict]:
        """The conversation as the Messages API expects it, byte-for-byte as first sent."""
        rows = self.db.execute(
            "SELECT role, content, extra FROM messages WHERE conversation_id = ? ORDER BY id",
            (conversation_id,),
        )
        return [{"role": r["role"], "content": json.loads(r["content"]),
                 **(json.loads(r["extra"]) if r["extra"] else {})} for r in rows]

    def transcript(self, conversation_id: int) -> list[dict]:
        """What the chat UI shows: user and assistant text only."""
        rows = self.db.execute(
            "SELECT role, content, model, created_at FROM messages"
            " WHERE conversation_id = ? AND role != 'system' ORDER BY id",
            (conversation_id,),
        )
        shown = ({"role": r["role"], "text": text_of(json.loads(r["content"])), "model": r["model"],
                  "at": r["created_at"]} for r in rows)
        return [m for m in shown if m["text"]]  # skips tool rounds, which carry no text

    # episodes (M4)

    def quiet_conversations(self, quiet_seconds: float) -> list[int]:
        """Conversations idle for a while with messages no episode covers yet."""
        rows = self.db.execute(
            "SELECT c.id FROM conversations c WHERE c.last_at < ? AND EXISTS (SELECT 1 FROM messages m"
            " WHERE m.conversation_id = c.id AND m.id > COALESCE(c.summarized_until, 0)) ORDER BY c.id",
            (time.time() - quiet_seconds,))
        return [r["id"] for r in rows]

    def unsummarized(self, conversation_id: int) -> list[dict]:
        """User and assistant text since the last episode, with message ids and times."""
        rows = self.db.execute(
            "SELECT m.id, m.role, m.content, m.created_at FROM messages m JOIN conversations c"
            " ON c.id = m.conversation_id WHERE m.conversation_id = ? AND m.id > COALESCE(c.summarized_until, 0)"
            " AND m.role != 'system' ORDER BY m.id", (conversation_id,))
        lines = ({"id": r["id"], "role": r["role"], "text": text_of(json.loads(r["content"])),
                  "at": r["created_at"]} for r in rows)
        return [line for line in lines if line["text"]]

    def mark_summarized(self, conversation_id: int, until: int | None = None) -> None:
        """Mark messages up to `until` (default: all so far) as covered. Pass the last id actually
        summarized, so messages that arrive while a summary is being written aren't skipped."""
        if until is None:
            until = self.db.execute("SELECT MAX(id) AS m FROM messages WHERE conversation_id = ?",
                                    (conversation_id,)).fetchone()["m"]
        self.db.execute("UPDATE conversations SET summarized_until = MAX(COALESCE(summarized_until, 0), ?)"
                        " WHERE id = ?", (until or 0, conversation_id))

    # login sessions

    def new_session(self) -> str:
        token = secrets.token_urlsafe(32)
        self.db.execute("INSERT INTO sessions (token, created_at) VALUES (?, ?)", (token, time.time()))
        return token

    def valid_session(self, token: str | None) -> bool:
        if not token:
            return False
        row = self.db.execute("SELECT created_at FROM sessions WHERE token = ?", (token,)).fetchone()
        return bool(row) and time.time() - row["created_at"] < SESSION_TTL


def load_sqlite_vec(db: sqlite3.Connection) -> bool:
    """Load the vector search extension; without it memory search falls back to keywords only."""
    try:
        import sqlite_vec

        db.enable_load_extension(True)
        sqlite_vec.load(db)
        db.enable_load_extension(False)
        return True
    except (ImportError, AttributeError, sqlite3.OperationalError) as e:
        log.warning("sqlite-vec unavailable, vector search off: %s", e)
        return False


def text_of(content: str | list[dict]) -> str:
    if isinstance(content, str):
        return content
    return "".join(block.get("text", "") for block in content if block.get("type") == "text")
