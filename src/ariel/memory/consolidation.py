"""Nightly consolidation (architecture §2): Sonnet reads all of Ariel's lasting memories once a night,
through the Batch API at half price, and reports duplicates, contradictions and stale memories.

Duplicates are merged automatically (the duplicate becomes history of the memory kept; nothing is lost).
Contradictions and stale memories are only flagged: they go to TO.REVIEW on the Memory page for Boris.
Sealed memories never leave Uranus, so they're never part of this. Episodes are a diary, not facts,
so they're left out too.
"""

import json
import logging
import time

import anthropic

from ariel.memory.memories import TRAVELS, Memory, describe

log = logging.getLogger(__name__)

MODEL = "claude-sonnet-5-5"
POLL_SECONDS = 30

SYSTEM = """You tidy the long-term memory of Ariel, Boris's personal AI companion. You get every lasting
memory, one per line with its id, kind, stability and dates. Report:

- merges: memories that say the same thing. `keep` is the best-worded one; `duplicates` the others.
  Only exact or near-exact duplicates of the same kind, never two related but different facts.
- reviews: things Boris should look at.
  - contradiction: memories that can't both be true now (ids of all involved).
  - stale: a volatile memory, or one with a date in it, that is probably no longer true by today.
  - unclear: a memory too vague or ambiguous to be useful.
  `note` says in one short sentence, addressed to Boris, what the problem is.

Be conservative: an empty result is normal. Never invent ids."""

SCHEMA = {
    "type": "object",
    "properties": {
        "merges": {"type": "array", "items": {
            "type": "object",
            "properties": {"keep": {"type": "integer"}, "duplicates": {"type": "array", "items": {"type": "integer"}}},
            "required": ["keep", "duplicates"], "additionalProperties": False}},
        "reviews": {"type": "array", "items": {
            "type": "object",
            "properties": {"kind": {"type": "string", "enum": ["contradiction", "stale", "unclear"]},
                           "ids": {"type": "array", "items": {"type": "integer"}},
                           "note": {"type": "string"}},
            "required": ["kind", "ids", "note"], "additionalProperties": False}},
    },
    "required": ["merges", "reviews"],
    "additionalProperties": False,
}


def lasting(memory: Memory) -> list[dict]:
    return [m for m in memory.all() if m["kind"] != "episodic" and m["sensitivity"] in TRAVELS]


def request_params(memories: list[dict], today: str, model: str = MODEL) -> dict:
    lines = "\n".join(f"{describe(m)} · {m['kind']}/{m['stability']}" for m in memories)
    return {
        "model": model,
        "max_tokens": 16000,
        "system": SYSTEM,
        "messages": [{"role": "user", "content": f"Today: {today}.\n\nMemories:\n{lines}"}],
        "output_config": {"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
    }


def apply(memory: Memory, result: dict) -> dict:
    """Apply a consolidation result. Every id is checked; anything invalid is skipped."""
    merged, flagged = [], []
    for m in result["merges"]:
        for dup in m["duplicates"]:
            if memory.merge(m["keep"], dup):
                merged.append((m["keep"], dup))
    for r in result["reviews"]:
        if (rid := memory.add_review(r["kind"], r["ids"], r["note"])) is not None:
            flagged.append(rid)
    return {"merged": merged, "reviews": flagged}


def run(memory: Memory, api_key: str | None, today: str, pending: str | None = None,
        wait_seconds: float = 2 * 3600) -> dict:
    """Submit (or resume) the nightly batch, wait for it, apply it.

    Returns {"batch": id, "done": bool, ...}. If the batch isn't finished within `wait_seconds`, it
    comes back with done=False so the next night can collect it with `pending`.
    """
    client = anthropic.Anthropic(api_key=api_key)
    if pending:
        batch_id = pending
    else:
        memories = lasting(memory)
        if len(memories) < 3:
            return {"batch": None, "done": True, "skipped": f"only {len(memories)} memories"}
        batch_id = client.messages.batches.create(requests=[
            {"custom_id": "consolidate", "params": request_params(memories, today)}]).id
    deadline = time.monotonic() + wait_seconds
    while client.messages.batches.retrieve(batch_id).processing_status != "ended":
        if time.monotonic() > deadline:
            return {"batch": batch_id, "done": False}
        time.sleep(POLL_SECONDS)
    for item in client.messages.batches.results(batch_id):
        if item.result.type != "succeeded":
            return {"batch": batch_id, "done": True, "error": item.result.type}
        message = item.result.message
        if message.stop_reason in ("refusal", "max_tokens"):
            return {"batch": batch_id, "done": True, "error": message.stop_reason}
        text = next(b.text for b in message.content if b.type == "text")
        return {"batch": batch_id, "done": True, **apply(memory, json.loads(text))}
    return {"batch": batch_id, "done": True, "error": "no result"}
