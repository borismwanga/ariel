"""Runs one turn: user message → system note → Ariel's reply, stored only when complete.

Storing the whole turn at once keeps the history valid: a system note must be followed by an assistant
reply, so a failed or refused turn leaves no trace and can simply be retried.
"""

from collections.abc import AsyncIterator
from datetime import datetime
from zoneinfo import ZoneInfo

from ariel.config import Settings
from ariel.conversation.context import system_blocks, turn_note
from ariel.memory.store import Store
from ariel.router.claude import Claude, Reply


class Ariel:
    def __init__(self, settings: Settings, store: Store, claude: Claude):
        self.settings = settings
        self.store = store
        self.claude = claude
        self.system = system_blocks(settings.persona_dir)
        self.tz = ZoneInfo(settings.timezone)

    async def turn(
        self, conversation_id: int, text: str, channel: str, deep: bool = False
    ) -> AsyncIterator[str | Reply]:
        s = self.settings
        model, effort = (s.deep_model, s.deep_effort) if deep else (s.chat_model, s.chat_effort)
        new = [
            {"role": "user", "content": text},
            {"role": "system", "content": turn_note(datetime.now(self.tz), channel)},
        ]
        messages = self.store.api_messages(conversation_id) + new
        async for item in self.claude.stream(model, effort, self.system, messages):
            if isinstance(item, Reply) and item.stop_reason != "refusal":
                self.store.append_turn(conversation_id, new + [
                    {"role": "assistant", "content": item.content, "model": item.model, "usage": item.usage},
                ])
            yield item
