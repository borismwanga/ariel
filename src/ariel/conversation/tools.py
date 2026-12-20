"""Ariel's tools: recall and remember (M2), episodes (M4), and web search / fetch (server-side). Declared from a conversation's first request
and never changed mid-conversation (a changed tool list is a history edit; conversations started before
a tool was added just lose their earlier thinking blocks, via drop_block).

Tool inputs stream eagerly, so the server doesn't validate them: every input is checked here before
anything touches the memory.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from ariel.config import REPO
from ariel.memory.memories import KINDS, STABILITIES, Memory, describe

MAX_EPISODE_DAYS = 62
# about_me: her own docs, read-only and limited to these files. Changes: the newest part only.
SELF_DOCS = {"overview": ("README.md", 12000), "decisions": ("docs/decisions.md", 16000),
             "architecture": ("docs/architecture.md", 14000), "changes": ("CHANGELOG.md", 8000)}

TOOLS = [
    {
        "name": "recall",
        "description": (
            "Search your memory about Boris. Use it when Boris refers to something the notes don't cover, "
            "before saying you don't know. Works in any language. Returns matching memories with ids."
        ),
        "eager_input_streaming": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "What to look for."},
                "include_past": {"type": "boolean",
                                 "description": "Also return memories that are no longer true."},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "remember",
        "description": (
            "Store a lasting fact about Boris, or a rule for how you should behave, when Boris asks you to "
            "remember it or plainly states it. One self-contained English sentence naming Boris "
            "(\"Boris\", \"Boris's\"; no he/she/his/her)."
        ),
        "eager_input_streaming": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "e.g. 'Boris now leads the data team at work.'"},
                "kind": {"type": "string", "enum": ["semantic", "procedural", "episodic"],
                         "description": "semantic = a fact; procedural = how to behave; episodic = an event."},
                "stability": {"type": "string", "enum": ["core", "stable", "volatile"],
                              "description": "core = identity-level, rarely changes; volatile = will change soon."},
                "sensitivity": {"type": "string", "enum": ["normal", "personal", "private"],
                                "description": "private for health, money details, relationships."},
                "tags": {"type": "array", "items": {"type": "string"}, "description": "e.g. ['work']"},
                "replaces": {"type": "integer",
                             "description": "Id of the memory this one replaces (12 for [m12]), if any."},
            },
            "required": ["content", "kind", "stability", "sensitivity"],
            "additionalProperties": False,
        },
    },
    {
        "name": "about_me",
        "description": (
            "Read your own documentation, to explain how you are made or why something is the way it is. "
            "overview: what you can do and how you're built; decisions: the design decisions and their "
            "reasons; architecture: the technical design; changes: the most recent changes to you."
        ),
        "eager_input_streaming": True,
        "input_schema": {
            "type": "object",
            "properties": {"part": {"type": "string", "enum": ["overview", "decisions", "architecture", "changes"]}},
            "required": ["part"],
            "additionalProperties": False,
        },
    },
    {
        "name": "episodes",
        "description": (
            "Read your diary: summaries of your past conversations with Boris between two dates (inclusive, "
            "Boris's local dates, YYYY-MM-DD). Use it for 'yesterday', 'last week', 'what did we discuss "
            "on…'. Today's date is in the system note. At most 62 days at a time."
        ),
        "eager_input_streaming": True,
        "input_schema": {
            "type": "object",
            "properties": {"start": {"type": "string"}, "end": {"type": "string"}},
            "required": ["start", "end"],
            "additionalProperties": False,
        },
    },
]


# Internet access: Anthropic runs these server-side (no code here runs them). Location is approximate on
# purpose (country and timezone only), for local results like opening hours or weather.
# The basic versions, not the newer dynamic-filtering ones (_20260209): measured 2026-12-20 on 4 questions
# in EN/FR/NL, the newer search used 3-7 searches per question, had rejected inputs and no citations, and
# gave a stale answer and a failed one; the basic search used 1 search each, cited sources, and was right
# every time.
SERVER_TOOLS = [
    {"type": "web_search_20250305", "name": "web_search", "max_uses": 5,
     "user_location": {"type": "approximate", "country": "BE", "timezone": "Europe/Brussels"}},
    {"type": "web_fetch_20250910", "name": "web_fetch", "max_uses": 3, "max_content_tokens": 20000,
     "citations": {"enabled": True}},
]
ALL_TOOLS = TOOLS + SERVER_TOOLS  # what each request declares


@dataclass
class ToolOutcome:
    result: str      # what the model reads
    is_error: bool
    event: dict | None  # what the UI shows, e.g. {"action": "remembered", "id": 12, "content": "..."}


def run_tool(memory: Memory, name: str, args: object, conversation_id: int,
             evidence: str | None = None, tz=None) -> ToolOutcome:
    if not isinstance(args, dict):
        return ToolOutcome("Invalid input: expected an object.", True, None)
    if name == "about_me":
        part = args.get("part")
        if part not in SELF_DOCS:
            return ToolOutcome(f"Invalid input: 'part' must be one of {', '.join(SELF_DOCS)}.", True, None)
        path, limit = SELF_DOCS[part]
        try:
            text = (REPO / path).read_text(encoding="utf-8")
        except OSError:
            return ToolOutcome(f"Your {part} documentation isn't available on this machine.", True, None)
        cut = "\n\n[… shortened]" if len(text) > limit else ""
        return ToolOutcome(text[:limit] + cut, False, {"action": "recalled", "query": f"about me: {part}", "count": 1})
    if name == "episodes":
        try:
            start, end = date.fromisoformat(args.get("start", "")), date.fromisoformat(args.get("end", ""))
        except (TypeError, ValueError):
            return ToolOutcome("Invalid input: 'start' and 'end' must be dates like 2026-12-19.", True, None)
        if end < start or (end - start).days > MAX_EPISODE_DAYS:
            return ToolOutcome(f"Invalid range: end must be after start, at most {MAX_EPISODE_DAYS} days.",
                               True, None)
        lo = datetime.combine(start, time.min, tz).timestamp()
        hi = datetime.combine(end + timedelta(days=1), time.min, tz).timestamp()
        found = memory.episodes(lo, hi)
        text = "\n".join(describe(m) for m in found) or "No diary entries for those dates."
        return ToolOutcome(text, False, {"action": "recalled", "query": f"diary {start} → {end}",
                                         "count": len(found)})
    if name == "recall":
        query = args.get("query")
        if not isinstance(query, str) or not query.strip():
            return ToolOutcome("Invalid input: 'query' must be a non-empty string.", True, None)
        found = memory.search(query, k=8, include_past=args.get("include_past") is True)
        text = "\n".join(describe(m) for m in found) or "Nothing found in memory."
        return ToolOutcome(text, False, {"action": "recalled", "query": query, "count": len(found)})
    if name == "remember":
        content, kind = args.get("content"), args.get("kind")
        stability, sensitivity = args.get("stability"), args.get("sensitivity")
        tags, replaces = args.get("tags", []), args.get("replaces")
        if not (isinstance(content, str) and content.strip() and kind in KINDS and stability in STABILITIES
                and sensitivity in ("normal", "personal", "private")
                and isinstance(tags, list) and all(isinstance(t, str) for t in tags)
                and (replaces is None or (isinstance(replaces, int) and not isinstance(replaces, bool)))):
            return ToolOutcome("Invalid input: check content, kind, stability, sensitivity, tags, replaces.",
                               True, None)
        try:
            mid = memory.add(content, kind, stability, sensitivity, tags,
                             source=f"conversation:{conversation_id}", replaces=replaces, evidence=evidence)
        except ValueError as e:
            return ToolOutcome(f"Not stored: {e}.", True, None)
        note = f" It replaces m{replaces}, kept as history." if replaces else ""
        return ToolOutcome(f"Stored as m{mid}.{note}", False,
                           {"action": "remembered", "id": mid, "content": content.strip(), "replaces": replaces})
    return ToolOutcome(f"Unknown tool '{name}'. Available: recall, remember, episodes, about_me.", True, None)
