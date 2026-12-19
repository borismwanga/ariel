"""Reflection (architecture §2, write path): after each exchange, a quieter part of Ariel decides what is
worth remembering. Haiku proposes operations as structured output; the policy here, in code, decides
what becomes active, what waits for Boris's approval, and what is ignored.
"""

import logging
from datetime import datetime

from ariel.memory.memories import KINDS, STABILITIES, Memory, describe

log = logging.getLogger(__name__)

MODEL = "claude-haiku-5-5"

SYSTEM = """You maintain the long-term memory of Ariel, Boris's personal AI companion.

You read one exchange between Boris and Ariel, together with what Ariel already remembers that might be
related, and decide what, if anything, should change in her memory.

Worth remembering: lasting facts about Boris's life (work, projects, people, places, plans with dates,
decisions, preferences, habits) and rules Boris gives for how Ariel should behave.
Not worth remembering: moods of the moment, small talk, hypotheticals, jokes, things Ariel said, general
knowledge, and anything already stored unchanged. Most exchanges contain nothing to remember: an empty
list is the usual, correct answer.

Operations:
- create: something new.
- supersede: something that changed; set `replaces` to the id of the memory it replaces.
- confirm: Boris repeated something already stored; set `replaces` to that id, content can be empty.
Never re-propose a memory marked "rejected by Boris".

For each operation:
- content: one self-contained English sentence naming Boris ("Boris", "Boris's"). Never use he, she,
  his or her: Boris's pronouns are unknown.
- kind: semantic (a fact), procedural (how Ariel should behave), episodic (an event worth recalling).
- stability: core (identity, rarely changes), stable (true for months), volatile (will change soon).
- sensitivity: private for health, exact money, sex, intimate relationship details, legal trouble;
  personal for family and feelings; otherwise normal.
- explicit: true only if Boris said it directly; false if you inferred it.
- confidence: 0 to 1, how sure you are it is true and lasting.
- evidence: Boris's exact words it comes from (a short quote)."""

SCHEMA = {
    "type": "object",
    "properties": {
        "operations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "op": {"type": "string", "enum": ["create", "supersede", "confirm"]},
                    "content": {"type": "string"},
                    "kind": {"type": "string", "enum": list(KINDS)},
                    "stability": {"type": "string", "enum": list(STABILITIES)},
                    "sensitivity": {"type": "string", "enum": ["normal", "personal", "private"]},
                    "tags": {"type": "array", "items": {"type": "string"}},
                    "replaces": {"type": ["integer", "null"]},
                    "explicit": {"type": "boolean"},
                    "confidence": {"type": "number"},
                    "evidence": {"type": "string"},
                },
                "required": ["op", "content", "kind", "stability", "sensitivity", "tags", "replaces",
                             "explicit", "confidence", "evidence"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["operations"],
    "additionalProperties": False,
}


def decide(op: dict) -> str:
    """The policy (architecture §2): 'active', 'proposed', or 'skip'. Code, not the model."""
    confidence = op["confidence"]
    if confidence < 0.5:
        return "skip"
    if op["sensitivity"] == "private":
        return "proposed"                       # sensitive: always Boris's call
    if op["explicit"] and confidence >= 0.8:
        return "active"                         # Boris said it
    if not op["explicit"] and op["sensitivity"] == "normal" and confidence >= 0.85:
        return "active"                         # a safe, confident inference
    return "proposed"


def prompt(user_text: str, reply_text: str, related: list[dict], now: datetime) -> str:
    known = "\n".join(f"- {describe(m)}" for m in related) or "(nothing related)"
    return (f"Today: {now:%A %d %B %Y}.\n\nWhat Ariel already remembers that might be related:\n{known}\n\n"
            f"The exchange:\nBoris: {user_text}\nAriel: {reply_text}")


class Reflector:
    def __init__(self, claude, memory: Memory, model: str = MODEL):
        self.claude, self.memory, self.model = claude, memory, model

    async def reflect(self, conversation_id: int, user_text: str, reply_text: str,
                      now: datetime) -> list[dict]:
        """Run one reflection and apply it. Returns what was done, for logging and tests."""
        related = self.memory.search(f"{user_text}\n{reply_text}", k=12,
                                     statuses=("active", "proposed", "rejected"),
                                     travels=("normal", "personal", "private"))
        data, usage = await self.claude.structured(self.model, "low", SYSTEM,
                                                   prompt(user_text, reply_text, related, now), SCHEMA)
        if not data:
            return []
        return [self.apply(op, conversation_id) for op in data["operations"]]

    def apply(self, op: dict, conversation_id: int) -> dict:
        source = f"reflection:conversation:{conversation_id}"
        if op["op"] == "confirm":
            done = op["replaces"] is not None and self.memory.confirm(op["replaces"])
            return {"op": "confirm", "id": op["replaces"], "done": bool(done)}
        status = decide(op)
        if status == "skip":
            return {"op": op["op"], "status": "skip", "content": op["content"]}
        replaces = op["replaces"] if op["op"] == "supersede" else None
        try:
            mid = self.memory.add(op["content"], op["kind"], op["stability"], op["sensitivity"], op["tags"],
                                  source=source, replaces=replaces, confidence=op["confidence"],
                                  confirmed=False, status=status, evidence=op["evidence"] or None)
        except ValueError as e:  # e.g. replaces an id that isn't active (anymore)
            log.info("reflection op ignored: %s", e)
            return {"op": op["op"], "status": "invalid", "error": str(e)}
        return {"op": op["op"], "status": status, "id": mid, "content": op["content"]}
