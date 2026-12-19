"""Ariel's tools in M2: recall and remember. Declared from a conversation's first request and never
changed mid-conversation (a changed tool list is a history edit).

Tool inputs stream eagerly, so the server doesn't validate them: every input is checked here before
anything touches the memory.
"""

from dataclasses import dataclass

from ariel.memory.memories import KINDS, STABILITIES, Memory, describe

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
]


@dataclass
class ToolOutcome:
    result: str      # what the model reads
    is_error: bool
    event: dict | None  # what the UI shows, e.g. {"action": "remembered", "id": 12, "content": "..."}


def run_tool(memory: Memory, name: str, args: object, conversation_id: int,
             evidence: str | None = None) -> ToolOutcome:
    if not isinstance(args, dict):
        return ToolOutcome("Invalid input: expected an object.", True, None)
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
    return ToolOutcome(f"Unknown tool '{name}'. Available: recall, remember.", True, None)
