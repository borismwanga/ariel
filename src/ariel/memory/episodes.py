"""Episodes (architecture §2): once a conversation has gone quiet, it becomes a dated entry in Ariel's
diary, an episodic memory. That's what answers "what did we talk about yesterday?".

Haiku writes the summary; a conversation that was only small talk leaves no entry. A conversation that
picks up again later gets a further entry for the new part.
"""

import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from ariel.memory.memories import Memory
from ariel.memory.store import Store

log = logging.getLogger(__name__)

MODEL = "claude-haiku-5-5"
QUIET = 30 * 60  # a conversation idle this long is summarized
MAX_CHARS = 60_000

SYSTEM = """You keep the diary of Ariel, Boris's personal AI companion. You read one conversation (or the
new part of one) and write its diary entry.

- worth_keeping: false if it was only greetings or small talk with nothing to recall later.
- summary: 1 to 4 sentences, in English, in the past tense, naming Boris ("Boris", "Boris's"; never he,
  she, his or her). What was discussed, decided, planned or felt; the specifics that would help Ariel
  pick the thread up later (names, numbers, dates, what was left open). No commentary. Don't state the
  conversation's own date or time of day: it is added in front of your summary.
- topics: 1 to 5 short lowercase tags, e.g. "work", "family", "homelab".
- sensitivity: private if it is mainly about health, money details, intimate relationships or legal
  trouble; personal if about family or feelings; otherwise normal."""

SCHEMA = {
    "type": "object",
    "properties": {
        "worth_keeping": {"type": "boolean"},
        "summary": {"type": "string"},
        "topics": {"type": "array", "items": {"type": "string"}},
        "sensitivity": {"type": "string", "enum": ["normal", "personal", "private"]},
    },
    "required": ["worth_keeping", "summary", "topics", "sensitivity"],
    "additionalProperties": False,
}


def part_of_day(dt: datetime) -> str:
    return ("night" if dt.hour < 6 else "morning" if dt.hour < 12 else "afternoon" if dt.hour < 18
            else "evening")


class Episodes:
    def __init__(self, claude, store: Store, memory: Memory, timezone: str, model: str = MODEL):
        self.claude, self.store, self.memory, self.model = claude, store, memory, model
        self.tz = ZoneInfo(timezone)

    async def summarize(self, conversation_id: int) -> int | None:
        """Write the diary entry for what's new in a conversation. Returns the memory id, if any."""
        lines = self.store.unsummarized(conversation_id)
        if not any(line["role"] == "user" for line in lines):
            self.store.mark_summarized(conversation_id, lines[-1]["id"] if lines else None)
            return None
        started = datetime.fromtimestamp(lines[0]["at"], self.tz)
        transcript = "\n".join(f"{'Boris' if l['role'] == 'user' else 'Ariel'}: {l['text']}" for l in lines)
        prompt = (f"Conversation of {started:%A %d %B %Y}, {part_of_day(started)}:\n\n"
                  f"{transcript[-MAX_CHARS:]}")
        data, _ = await self.claude.structured(self.model, "low", SYSTEM, prompt, SCHEMA)
        mid = None
        if data and data["worth_keeping"] and data["summary"].strip():
            content = f"{started:%A %d %B %Y} ({part_of_day(started)}): {data['summary'].strip()}"
            topics = [t.strip().lower() for t in data["topics"] if t.strip()][:5]
            mid = self.memory.add(content, kind="episodic", stability="stable",
                                  sensitivity=data["sensitivity"], tags=["conversation", *topics],
                                  source=f"episode:conversation:{conversation_id}", confirmed=False,
                                  at=lines[0]["at"])
        if data is not None:  # a refused or failed call is retried on the next run
            self.store.mark_summarized(conversation_id, lines[-1]["id"])
        return mid

    async def run_due(self, quiet: float = QUIET) -> list[int]:
        made = []
        for cid in self.store.quiet_conversations(quiet):
            try:
                if (mid := await self.summarize(cid)) is not None:
                    made.append(mid)
            except Exception as e:  # one bad conversation must not stop the others
                log.warning("episode for conversation %s failed: %r", cid, e)
        return made
