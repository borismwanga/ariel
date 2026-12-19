"""Streaming calls to the Claude API.

Thinking is adaptive (the default on current models) and depth is set with effort. Opus 5.5 and
Sonnet 5.5 get server-side refusal fallback; Haiku 5.5 has none.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass

import anthropic

FALLBACK_BETA = "server-side-fallback-2026-07-01"
MODELS_WITH_FALLBACK = {"claude-opus-5-5", "claude-sonnet-5-5"}
MAX_TOKENS = 16000


@dataclass
class Reply:
    content: list[dict]  # every block, unchanged, to be sent back on later turns
    text: str
    model: str
    stop_reason: str
    usage: dict


class Claude:
    def __init__(self, api_key: str | None = None):
        # api_key None lets the SDK use ANTHROPIC_API_KEY or an `ant auth login` profile.
        self.client = anthropic.AsyncAnthropic(api_key=api_key)

    async def stream(
        self, model: str, effort: str, system: list[dict], messages: list[dict]
    ) -> AsyncIterator[str | Reply]:
        """Yield text deltas as they arrive, then one final Reply."""
        extra = {"betas": [FALLBACK_BETA], "fallbacks": "default"} if model in MODELS_WITH_FALLBACK else {}
        async with self.client.beta.messages.stream(
            model=model,
            max_tokens=MAX_TOKENS,
            system=system,
            messages=messages,
            thinking={"type": "adaptive"},
            output_config={"effort": effort},
            cache_control={"type": "ephemeral"},
            **extra,
        ) as stream:
            async for event in stream:
                if event.type == "text":
                    yield event.text
            final = await stream.get_final_message()
        yield Reply(
            content=[block.to_dict() for block in final.content],
            text="".join(block.text for block in final.content if block.type == "text"),
            model=final.model,
            stop_reason=final.stop_reason,
            usage=final.usage.to_dict(),
        )
