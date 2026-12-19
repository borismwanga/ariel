"""Runs one turn: classify effort → recall → Boris's message and a system note → Ariel's reply, with tool
rounds (recall / remember) as needed. The turn is stored only when complete.

Storing the whole turn at once keeps the history valid: a system note must be followed by an assistant
reply, so a failed or refused turn leaves no trace and can simply be retried. (A memory Ariel stored
during a failed turn stays: it was shown to Boris as it happened.)
"""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from ariel.config import Settings
from ariel.conversation.context import ids_in, system_blocks, turn_note
from ariel.conversation.tools import TOOLS, run_tool
from ariel.memory.memories import AUTO_DISTANCE, Memory
from ariel.memory.store import Store
from ariel.router.claude import Claude, Reply
from ariel.router.effort import LEVELS, EffortClassifier

MAX_TOOL_ROUNDS = 4
BOOKKEEPING = ("model", "usage")  # stored with a message, never sent back to the API


@dataclass
class Event:
    kind: str  # "turn" (effort chosen, memories recalled) or "memory" (recalled / remembered)
    data: dict


class Ariel:
    def __init__(self, settings: Settings, store: Store, claude: Claude, memory: Memory,
                 effort: EffortClassifier):
        self.settings, self.store, self.claude = settings, store, claude
        self.memory, self.effort = memory, effort
        self.tz = ZoneInfo(settings.timezone)

    async def turn(self, conversation_id: int, text: str, channel: str,
                   deep: bool = False) -> AsyncIterator[str | Event | Reply]:
        s = self.settings
        history = self.store.api_messages(conversation_id)
        system = self.store.system(conversation_id)
        if system is None:
            system = system_blocks(s.persona_dir, self.memory.profile())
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
                outcome = run_tool(self.memory, block["name"], block.get("input"), conversation_id)
                results.append({"type": "tool_result", "tool_use_id": block["id"], "content": outcome.result,
                                **({"is_error": True} if outcome.is_error else {})})
                if outcome.event:
                    yield Event("memory", outcome.event)
            new.append({"role": "user", "content": results})

        self.store.append_turn(conversation_id, new)
        yield reply


def current_effort(history: list[dict], default: str) -> str:
    """The effort in force: the last effort-only system message, else the conversation's top-level one."""
    for m in reversed(history):
        if m["role"] == "system" and "output_config" in m:
            return m["output_config"]["effort"]
    return default


def api_view(messages: list[dict]) -> list[dict]:
    return [{k: v for k, v in m.items() if k not in BOOKKEEPING} for m in messages]
