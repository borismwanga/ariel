"""Runs one turn: classify effort → recall → Boris's message and a system note → Ariel's reply, with tool
rounds (recall / remember / episodes, and server-side web search / fetch) as needed. The turn is stored only when complete; then reflection runs in the
background (M3) and never delays the reply.

Storing the whole turn at once keeps the history valid: a system note must be followed by an assistant
reply, so a failed or refused turn leaves no trace and can simply be retried. (A memory Ariel stored
during a failed turn stays: it was shown to Boris as it happened.)
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Coroutine
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from ariel.calendars import Calendars
from ariel.config import Settings
from ariel.conversation.context import ids_in, system_blocks, turn_note
from ariel.conversation.tools import ALL_TOOLS, run_tool
from ariel.memory.memories import AUTO_DISTANCE, Memory
from ariel.memory.reflection import Reflector
from ariel.memory.store import Store, text_of
from ariel.router.claude import Claude, Reply
from ariel.router.effort import LEVELS, EffortClassifier
from ariel.work import Work

log = logging.getLogger(__name__)

MAX_ROUNDS = 6  # tool rounds plus resumed server-side turns (pause_turn)
BOOKKEEPING = ("model", "usage")  # stored with a message, never sent back to the API


class TurnUnfinished(RuntimeError):
    """The turn hit MAX_ROUNDS mid-tool. Not stored: a dangling tool call would break the next turn."""


@dataclass
class Event:
    kind: str  # "turn" (effort, recall), "memory" (recalled / remembered), "web" (searched / read), "sources"
    data: dict


class Ariel:
    def __init__(self, settings: Settings, store: Store, claude: Claude, memory: Memory,
                 effort: EffortClassifier, reflector: Reflector | None = None, work: Work | None = None,
                 calendars: Calendars | None = None, homelab=None):
        self.settings, self.store, self.claude = settings, store, claude
        self.memory, self.effort, self.reflector = memory, effort, reflector
        self.work = work or Work(store.db)
        self.calendars = calendars
        self.homelab = homelab  # Sol, read-only (homelab.py)
        self.initiative = None  # set by Initiative(ariel): what she already sent today goes into new conversations
        self.tz = ZoneInfo(settings.timezone)
        self.background: set[asyncio.Task] = set()

    def spawn(self, coroutine: Coroutine) -> None:
        """Run work after the reply without blocking it; failures are logged, never shown mid-chat."""
        task = asyncio.create_task(coroutine)
        self.background.add(task)

        def done(t: asyncio.Task) -> None:
            self.background.discard(t)
            if not t.cancelled() and t.exception():
                log.warning("background task failed: %r", t.exception())
        task.add_done_callback(done)

    async def turn(self, conversation_id: int, text: str, channel: str,
                   deep: bool = False) -> AsyncIterator[str | Event | Reply]:
        s = self.settings
        history = self.store.api_messages(conversation_id)
        system = self.store.system(conversation_id)
        if system is None:
            today = datetime.now(self.tz).date()
            agenda = await asyncio.to_thread(self.calendars.summary, today) if self.calendars else ""
            told = self.initiative.today_text(datetime.now(self.tz)) if self.initiative else ""
            system = system_blocks(s.persona_dir, self.memory.profile(), self.memory.recent_episodes(),
                                   "\n\n".join(x for x in (self.work.summary(today), agenda, told) if x))
            self.store.freeze_system(conversation_id, system)

        level, reason = await asyncio.to_thread(self.effort.classify, text)
        model = s.deep_model if deep else s.chat_model
        if deep and LEVELS.index(level) < LEVELS.index(s.deep_effort):
            level, reason = s.deep_effort, "THINK.DEEP"

        seen = ids_in(history, system)
        found = await asyncio.to_thread(self.memory.search, text, 6, max_distance=AUTO_DISTANCE)
        recalled = [m for m in found if m["id"] not in seen]

        new: list[dict] = []
        if level != current_effort(history, s.chat_effort):
            new.append({"role": "system", "content": [], "output_config": {"effort": level}})
        new += [{"role": "user", "content": text},
                {"role": "system", "content": turn_note(datetime.now(self.tz), channel, recalled)}]
        yield Event("turn", {"effort": level, "reason": reason, "model": model,
                             "recalled": [m["id"] for m in recalled]})

        reply, sources = None, {}
        for _ in range(MAX_ROUNDS):
            if reply is not None and reply.text:
                yield "\n\n"
            async for item in self.claude.stream(model, s.chat_effort, system,
                                                 api_view(history + new), ALL_TOOLS):
                if isinstance(item, Reply):
                    reply = item
                else:
                    yield item
            reply.effort = level
            if reply.stop_reason == "refusal":
                yield reply
                return
            new.append({"role": "assistant", "content": reply.content,
                        "model": reply.model, "usage": reply.usage})
            for activity in web_activity(reply.content):
                yield Event("web", activity)
            sources |= cited(reply.content)
            if reply.stop_reason == "pause_turn":
                continue  # a long server-side search paused: send the same turn again, it resumes
            tool_uses = [b for b in reply.content if b.get("type") == "tool_use"]
            if reply.stop_reason != "tool_use" or not tool_uses:
                break
            results = []
            for block in tool_uses:
                outcome = run_tool(self.memory, block["name"], block.get("input"), conversation_id,
                                   evidence=text, tz=self.tz, work=self.work, calendars=self.calendars,
                                   homelab=self.homelab)
                results.append({"type": "tool_result", "tool_use_id": block["id"], "content": outcome.result,
                                **({"is_error": True} if outcome.is_error else {})})
                if outcome.event:
                    yield Event("memory", outcome.event)
            new.append({"role": "user", "content": results})
        else:
            raise TurnUnfinished(f"stopped after {MAX_ROUNDS} rounds without a final answer")

        if sources:
            yield Event("sources", {"items": [{"url": u, "title": t} for u, t in sources.items()]})
        self.store.append_turn(conversation_id, new)
        if self.reflector and reason != "short":
            said = "\n\n".join(t for m in new if m["role"] == "assistant" and (t := text_of(m["content"])))
            self.spawn(self.reflector.reflect(conversation_id, text, said, datetime.now(self.tz)))
        yield reply


def current_effort(history: list[dict], default: str) -> str:
    """The effort in force: the last effort-only system message, else the conversation's top-level one."""
    for m in reversed(history):
        if m["role"] == "system" and "output_config" in m:
            return m["output_config"]["effort"]
    return default


def web_activity(content: list[dict]) -> list[dict]:
    """What Ariel did on the internet in this reply: searches and pages read (server-side tool calls)."""
    out = []
    for b in content:
        if b.get("type") == "server_tool_use" and isinstance(b.get("input"), dict):
            args = b["input"].get("params", b["input"])  # some calls wrap their input in "params"
            what = str(args.get("query") or args.get("url") or "") if isinstance(args, dict) else ""
            if what and b.get("name") in ("web_search", "web_fetch"):
                out.append({"action": "searched" if b["name"] == "web_search" else "read", "what": what})
    return out


def cited(content: list[dict]) -> dict[str, str]:
    """Sources cited in the reply's text: {url: title}."""
    return {c["url"]: c.get("title") or c["url"] for b in content if b.get("type") == "text"
            for c in b.get("citations") or []
            if isinstance(c, dict) and str(c.get("url", "")).startswith(("https://", "http://"))}


def api_view(messages: list[dict]) -> list[dict]:
    return [{k: v for k, v in m.items() if k not in BOOKKEEPING} for m in messages]
