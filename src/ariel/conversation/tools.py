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
from ariel.work import PROJECT_STATUSES, Work, WorkError, describe_project, describe_task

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
        "name": "work_view",
        "description": (
            "Look at Boris's projects and tasks. overview: active and paused projects with next steps and "
            "open tasks; project: one project in full (tasks, recently done, history), by id or name; tasks: "
            "open tasks, optionally for one project or due on or before a date."
        ),
        "eager_input_streaming": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "scope": {"type": "string", "enum": ["overview", "project", "tasks"]},
                "project": {"type": "string", "description": "Project id (like 3 for [p3]) or name."},
                "due_before": {"type": "string", "description": "YYYY-MM-DD, for tasks."},
                "include_finished": {"type": "boolean", "description": "overview: also done and dropped projects."},
            },
            "required": ["scope"],
            "additionalProperties": False,
        },
    },
    {
        "name": "project",
        "description": (
            "Create or update one of Boris's projects, and log what happened on it. Use it when Boris starts, "
            "changes, finishes or reports progress on a project. Only the fields given change."
        ),
        "eager_input_streaming": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["create", "update"]},
                "project": {"type": "string", "description": "For update: id or name."},
                "name": {"type": "string"},
                "description": {"type": "string", "description": "What it is and what done looks like."},
                "area": {"type": "string", "description": "e.g. work, personal, homelab."},
                "status": {"type": "string", "enum": ["active", "paused", "done", "dropped"]},
                "focus": {"type": "boolean", "description": "One of this week's priorities."},
                "next_step": {"type": "string"},
                "blockers": {"type": "string", "description": "What's in the way; empty string when unblocked."},
                "due": {"type": "string", "description": "YYYY-MM-DD, or empty string to clear."},
                "note": {"type": "string", "description": "What happened, for the project's history."},
                "note_kind": {"type": "string", "enum": ["progress", "decision", "blocker", "note"]},
            },
            "required": ["action"],
            "additionalProperties": False,
        },
    },
    {
        "name": "task",
        "description": (
            "Add, change, complete or drop a task for Boris, optionally in a project. Use it when Boris "
            "mentions something to do, or says something is done."
        ),
        "eager_input_streaming": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["add", "update", "done", "drop", "reopen"]},
                "id": {"type": "integer", "description": "For everything but add: the task id (12 for [t12])."},
                "title": {"type": "string"},
                "project": {"type": "string", "description": "Project id or name, or empty for none."},
                "priority": {"type": "string", "enum": ["high", "normal", "low"]},
                "due": {"type": "string", "description": "YYYY-MM-DD, or empty string to clear."},
                "notes": {"type": "string"},
            },
            "required": ["action"],
            "additionalProperties": False,
        },
    },
    {
        "name": "calendar",
        "description": (
            "Read Boris's calendars (read-only) between two dates, inclusive, Boris's local dates "
            "(YYYY-MM-DD). Use it to plan a day, find free time, or answer 'what do I have on…'. At most 62 "
            "days at a time. A work calendar may only show 'busy' blocks."
        ),
        "eager_input_streaming": True,
        "input_schema": {
            "type": "object",
            "properties": {"start": {"type": "string"}, "end": {"type": "string"}},
            "required": ["start", "end"],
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
        "name": "my_code",
        "description": (
            "Read how you are made: your own repository (code, character bible, docs, deploy, tests), "
            "read-only. list: every file; read: one file with line numbers (long files continue with "
            "start_line); search: a word, phrase or regex across all of them, with file:line. Use it when "
            "Boris asks how something in you works, or before saying what you can or can't do in detail. "
            "Quote what you find; don't guess at code you haven't read."
        ),
        "eager_input_streaming": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["list", "read", "search"]},
                "path": {"type": "string", "description": "For read: a path from list, e.g. src/ariel/initiative.py"},
                "start_line": {"type": "integer", "description": "For read: the first line (default 1)."},
                "query": {"type": "string", "description": "For search."},
            },
            "required": ["action"],
            "additionalProperties": False,
        },
    },
    {
        "name": "homelab",
        "description": (
            "See Boris's home lab (Sol), read-only: what Boris's own dashboards see. status: Sol, the VMs "
            "and PCs (running or not, CPU, uptime) and each service (up with response time, or down), right "
            "now. alerts: what went down and came back (Uptime Kuma). updates: new container images "
            "available (Diun). Use it for 'is everything ok?', 'what went down this week?', 'anything to "
            "update?'. You can't start, stop or change anything: tell Boris what to do, in Orrery Control "
            "or Portainer."
        ),
        "eager_input_streaming": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "view": {"type": "string", "enum": ["status", "alerts", "updates"]},
                "days": {"type": "integer", "description": "For alerts and updates: how far back (1–31, default 1)."},
            },
            "required": ["view"],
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


def run_work(work: Work, name: str, args: dict, conversation_id: int, today: date) -> ToolOutcome:
    """The project and task tools. WorkError messages go back to Ariel so she can correct the call."""
    source = f"conversation:{conversation_id}"
    s = lambda key: args.get(key) if isinstance(args.get(key), str) else None  # strings only  # noqa: E731
    try:
        if name == "work_view":
            scope = args.get("scope")
            if scope == "overview":
                statuses = PROJECT_STATUSES if args.get("include_finished") is True else ("active", "paused")
                found = work.projects(statuses)
                text = "\n".join(describe_project(p, today) for p in found) or "No projects tracked."
                loose = [t for t in work.tasks() if not t["project_id"]]
                if loose:
                    text += "\n\nTasks without a project:\n" + "\n".join(describe_task(t, today) for t in loose)
                return ToolOutcome(text, False, None)
            if scope == "project":
                p = work.find_project(s("project"))
                if not p:
                    return ToolOutcome(f"No single project matches '{s('project')}'. Try the id or the full name.", True, None)
                p["open_tasks"] = len(work.tasks(project_id=p["id"]))
                parts = [describe_project(p, today)]
                if p["description"]:
                    parts.append(f"About: {p['description']}")
                open_ = work.tasks(project_id=p["id"])
                parts.append("Open tasks:\n" + ("\n".join(describe_task(t, today) for t in open_) or "none"))
                done = work.done_recently(p["id"])
                if done:
                    parts.append("Recently done:\n" + "\n".join(f"[t{t['id']}] {t['title']}" for t in done))
                history = work.log(p["id"])
                parts.append("History (newest first):\n" + "\n".join(
                    f"{datetime.fromtimestamp(e['at']).date().isoformat()} {e['kind']}: {e['text']}" for e in history))
                return ToolOutcome("\n\n".join(parts), False, None)
            if scope == "tasks":
                p = work.find_project(s("project")) if s("project") else None
                if s("project") and not p:
                    return ToolOutcome(f"No single project matches '{s('project')}'.", True, None)
                found = work.tasks(project_id=p["id"] if p else None, due_before=s("due_before"))
                return ToolOutcome("\n".join(describe_task(t, today) for t in found) or "No open tasks match.", False, None)
            return ToolOutcome("Invalid input: scope must be overview, project or tasks.", True, None)

        if name == "project":
            fields = {k: args[k] for k in ("name", "description", "area", "status", "next_step", "blockers", "due")
                      if isinstance(args.get(k), str)}
            if isinstance(args.get("focus"), bool):
                fields["focus"] = args["focus"]
            note, kind = s("note") or "", s("note_kind") or "progress"
            if args.get("action") == "create":
                pid = work.create_project(fields.pop("name", ""), source=source, **fields)
                if note:
                    work.update_project(pid, source=source, note=note, note_kind=kind)
                p = work.project(pid)
                return ToolOutcome(f"Created {describe_project(p, today)}", False,
                                   {"action": "work", "what": f"new project p{pid} · {p['name']}"})
            if args.get("action") == "update":
                p = work.find_project(s("project"))
                if not p:
                    return ToolOutcome(f"No single project matches '{s('project')}'. Use the id or full name.", True, None)
                p = work.update_project(p["id"], source=source, note=note, note_kind=kind, **fields)
                p["open_tasks"] = len(work.tasks(project_id=p["id"]))
                changed = ", ".join(sorted(fields)) or ("logged" if note else "nothing")
                return ToolOutcome(f"Updated ({changed}): {describe_project(p, today)}", False,
                                   {"action": "work", "what": f"p{p['id']} · {p['name']} · {changed}"})
            return ToolOutcome("Invalid input: action must be create or update.", True, None)

        if name == "task":
            action = args.get("action")
            fields = {k: args[k] for k in ("title", "priority", "due", "notes") if isinstance(args.get(k), str)}
            if "project" in args and isinstance(args["project"], str):
                fields["project"] = args["project"]
            if action == "add":
                tid = work.add_task(fields.pop("title", ""), fields.pop("project", None), source=source, **fields)
                t = work.task(tid)
                return ToolOutcome(f"Added {describe_task(t, today)}", False,
                                   {"action": "work", "what": f"new task t{tid} · {t['title']}"})
            tid = args.get("id")
            if not isinstance(tid, int) or isinstance(tid, bool):
                return ToolOutcome("Invalid input: 'id' (the task number) is required.", True, None)
            status = {"done": "done", "drop": "dropped", "reopen": "open"}.get(action)
            if action not in ("update", "done", "drop", "reopen"):
                return ToolOutcome("Invalid input: action must be add, update, done, drop or reopen.", True, None)
            t = work.update_task(tid, source=source, **fields, **({"status": status} if status else {}))
            return ToolOutcome(f"Task now: {describe_task(t, today)}", False,
                               {"action": "work", "what": f"task t{tid} · {t['title']} · {action}"})
    except WorkError as e:
        return ToolOutcome(f"Not done: {e}.", True, None)
    return ToolOutcome(f"Unknown work tool '{name}'.", True, None)


def run_calendar(calendars, args: dict, tz) -> ToolOutcome:
    if calendars is None or not calendars.configured:
        return ToolOutcome("No calendars are connected yet (Boris adds them with `ariel calendar add`).", True, None)
    try:
        start, end = date.fromisoformat(args.get("start", "")), date.fromisoformat(args.get("end", ""))
        events, errors = calendars.events(start, end)
    except (TypeError, ValueError) as e:
        return ToolOutcome(f"Invalid input: {e}. Dates look like 2026-12-23.", True, None)
    today = datetime.now(tz).date()
    lines = [e.describe(calendars.tz, today) for e in events] or ["Nothing scheduled between those dates."]
    lines += [f"(calendar '{n}' couldn't be read: {err})" for n, err in errors.items()]
    return ToolOutcome("\n".join(lines), False,
                       {"action": "recalled", "query": f"calendar {start} → {end}", "count": len(events)})


def run_tool(memory: Memory, name: str, args: object, conversation_id: int,
             evidence: str | None = None, tz=None, work: Work | None = None, calendars=None,
             homelab=None) -> ToolOutcome:
    if not isinstance(args, dict):
        return ToolOutcome("Invalid input: expected an object.", True, None)
    if name == "calendar":
        return run_calendar(calendars, args, tz)
    if name == "homelab":
        view = args.get("view")
        if homelab is None:
            return ToolOutcome("The home lab isn't connected on this machine.", True, None)
        if view == "status":
            text = homelab.status()
        elif view in ("alerts", "updates"):
            text = homelab.events(args.get("days") or 1, view[:-1])
        else:
            return ToolOutcome("Invalid input: 'view' must be status, alerts or updates.", True, None)
        return ToolOutcome(text, False, {"action": "recalled", "query": f"home lab: {view}", "count": 1})
    if name in ("work_view", "project", "task"):
        if work is None:
            return ToolOutcome("Projects and tasks aren't available here.", True, None)
        return run_work(work, name, args, conversation_id, datetime.now(tz).date())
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
    if name == "my_code":
        from ariel import selfcode
        action, what = args.get("action"), args.get("path") or args.get("query") or "files"
        try:
            if action == "list":
                text = selfcode.listing()
            elif action == "read":
                text = selfcode.read(args.get("path", ""), args.get("start_line") or 1)
            elif action == "search":
                text = selfcode.search(args.get("query", ""))
            else:
                return ToolOutcome("Invalid input: 'action' must be list, read or search.", True, None)
        except (selfcode.CodeError, OSError) as e:
            return ToolOutcome(str(e), True, None)
        return ToolOutcome(text, False, {"action": "recalled", "query": f"my code: {what}", "count": 1})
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
    return ToolOutcome(f"Unknown tool '{name}'. Available: recall, remember, episodes, about_me, "
                       "work_view, project, task, calendar.", True, None)
