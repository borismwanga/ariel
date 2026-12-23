"""Streaming calls to the Claude API.

- Thinking is adaptive; depth comes from effort. The top-level effort stays fixed for a conversation,
  and per-message effort changes ride in the history as effort-only system messages (beta), so the
  prompt cache survives them.
- block_binding drop_block: if a conversation's history or system prompt ever differs from when a
  thinking block was made, the stale block is dropped instead of failing the request.
- Opus 5.5 and Sonnet 5.5 get server-side refusal fallback; Haiku 5.5 has none.
"""

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass

import anthropic

FALLBACK_BETA = "server-side-fallback-2026-07-01"
EFFORT_BETA = "mid-conversation-output-config-2026-07-01"
BINDING_BETA = "thinking-binding-controls-2026-08-01"
MODELS_WITH_FALLBACK = {"claude-opus-5-5", "claude-sonnet-5-5"}
MAX_TOKENS = 16000


@dataclass
class Reply:
    content: list[dict]  # every block, unchanged, to be sent back on later turns
    text: str
    model: str
    stop_reason: str
    usage: dict
    effort: str = ""


class Claude:
    def __init__(self, api_key: str | None = None):
        # api_key None lets the SDK use ANTHROPIC_API_KEY or an `ant auth login` profile.
        self.client = anthropic.AsyncAnthropic(api_key=api_key)

    async def complete(self, model: str, effort: str, system: list[dict], prompt: str) -> str:
        """One short reply with Ariel's full system prompt and no conversation (briefs, nudges)."""
        extra = {"betas": [FALLBACK_BETA], "fallbacks": "default"} if model in MODELS_WITH_FALLBACK else {}
        response = await self.client.beta.messages.create(
            model=model, max_tokens=2000, system=system,
            messages=[{"role": "user", "content": prompt}],
            output_config={"effort": effort}, **extra)
        if response.stop_reason == "refusal":
            return "SKIP"
        return "".join(b.text for b in response.content if b.type == "text")

    async def structured(self, model: str, effort: str, system: str, prompt: str,
                         schema: dict) -> tuple[dict | None, dict]:
        """One background call whose answer must match a JSON schema. Returns (data or None, usage)."""
        response = await self.client.messages.create(
            model=model,
            max_tokens=4000,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
        )
        if response.stop_reason in ("refusal", "max_tokens"):
            return None, response.usage.to_dict()
        text = next(b.text for b in response.content if b.type == "text")
        return json.loads(text), response.usage.to_dict()

    async def stream(self, model: str, effort: str, system: list[dict], messages: list[dict],
                     tools: list[dict] | None = None) -> AsyncIterator[str | Reply]:
        """Yield text deltas as they arrive, then one final Reply."""
        betas = [EFFORT_BETA, BINDING_BETA]
        extra = {}
        if model in MODELS_WITH_FALLBACK:
            betas.append(FALLBACK_BETA)
            extra["fallbacks"] = "default"
        if tools:
            extra["tools"] = tools
        async with self.client.beta.messages.stream(
            model=model,
            max_tokens=MAX_TOKENS,
            system=system,
            messages=messages,
            thinking={"type": "adaptive", "block_binding": {"prefix_mismatch_behavior": "drop_block"}},
            output_config={"effort": effort},
            cache_control={"type": "ephemeral"},
            betas=betas,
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
