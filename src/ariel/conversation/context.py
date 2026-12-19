"""Builds the layers Ariel sees (architecture §2): a frozen, cached system prompt, then per-turn notes.

The system prompt must stay byte-identical between turns, or the prompt cache misses and earlier thinking
blocks are invalidated. Anything that changes per turn goes into a mid-conversation system message.
"""

import re
from datetime import datetime
from pathlib import Path

HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)


def load_prompt(path: Path) -> str:
    """A persona file without its HTML comments (notes for humans)."""
    return HTML_COMMENT.sub("", path.read_text(encoding="utf-8")).strip()


def system_blocks(persona_dir: Path) -> list[dict]:
    blocks = [
        {"type": "text", "text": load_prompt(persona_dir / "ariel.md")},
        {"type": "text", "text": load_prompt(persona_dir / "capabilities.md")},
    ]
    blocks[-1]["cache_control"] = {"type": "ephemeral"}
    return blocks


def turn_note(now: datetime, channel: str) -> str:
    """The system note appended after each user message."""
    return f"Boris's local time: {now:%A %d %B %Y, %H:%M} ({now.tzname()}). Channel: {channel}."
