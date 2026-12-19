"""Runs one turn: classify effort → recall → Boris's message and a system note → Ariel's reply, with tool
rounds (recall / remember) as needed. The turn is stored only when complete; then reflection runs in the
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

from ariel.config import Settings
from ariel.conversation.context import ids_in, system_blocks, turn_note
from ariel.conversation.tools import TOOLS, run_tool
from ariel.memory.memories import AUTO_DISTANCE, Memory
from ariel.memory.reflection import Reflector
from ariel.memory.store import Store, text_of
from ariel.router.claude import Claude, Reply
from ariel.router.effort import LEVELS, EffortClassifier

log = logging.getLogger(__name__)

MAX_TOOL_ROUNDS = 4
BOOKKEEPING = ("model", "usage")  # stored with a message, never sent back to the API


@dataclass
class Event:
    kind: str  # "turn" (effort chosen, memories recalled) or "memory" (recalled / remembered)
    data: dict


class Ariel:
    def __init__(self, settings: Settings, store: Store, claude: Claude, memory: Memory,
                 effort: EffortClassifier, reflector: Reflector | None = None):
        self.settings, self.store, self.claude = settings, store, claude
        self.memory, self.effort, self.reflector = memory, effort, reflector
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
            system = system_blocks(s.persona_dir, self.memory.profile(), self.memory.recent_episodes())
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

        reply = None
        for _ in range(MAX_TOOL_ROUNDS):
            if reply is not None and reply.text:
                yield "\n\n"
            async for item in self.claude.stream(model, s.chat_effort, system,
                                                 api_view(history + new), TOOLS):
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
            tool_uses = [b for b in reply.content if b.get("type") == "tool_use"]
            if reply.stop_reason != "tool_use" or not tool_uses:
                break
            results = []
            for block in tool_uses:
                outcome = run_tool(self.memory, block["name"], block.get("input"), conversation_id,
                                   evidence=text, tz=self.tz)
                results.append({"type": "tool_result", "tool_use_id": block["id"], "content": outcome.result,
                                **({"is_error": True} if outcome.is_error else {})})
                if outcome.event:
                    yield Event("memory", outcome.event)
            new.append({"role": "user", "content": results})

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


def api_view(messages: list[dict]) -> list[dict]:
    return [{k: v for k, v in m.items() if k not in BOOKKEEPING} for m in messages]
