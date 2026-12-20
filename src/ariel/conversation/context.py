"""Builds the layers Ariel sees (architecture §2).

1. character bible + capabilities, and 2. the profile ("what you know about Boris"): the system
prompt, frozen per conversation when it starts, so it stays byte-identical between turns (prompt cache,
preserved thinking). A changed bible or profile applies from the next conversation.
3. The conversation, append-only. 4. Per turn: a system note after Boris's message with the time and
the memories that look relevant.
"""

import re
from datetime import datetime
from pathlib import Path

from ariel.memory.memories import describe

HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)


def load_prompt(path: Path) -> str:
    """A persona file without its HTML comments (notes for humans)."""
    return HTML_COMMENT.sub("", path.read_text(encoding="utf-8")).strip()


def profile_text(profile: list[dict], episodes: list[dict] | None = None) -> str:
    facts = [describe(m) for m in profile if m["kind"] != "procedural"]
    rules = [describe(m) for m in profile if m["kind"] == "procedural"]
    lines = ["# What you know about Boris", ""]
    lines += [f"- {f}" for f in facts] or ["Nothing yet. Your memory is new; it fills as Boris tells you things."]
    if rules:
        lines += ["", "## How Boris wants you to behave", ""] + [f"- {r}" for r in rules]
    if episodes:
        lines += ["", "## Your last conversations (from your diary)", ""] + [f"- {describe(e)}" for e in episodes]
    return "\n".join(lines)


def system_blocks(persona_dir: Path, profile: list[dict] | None = None,
                  episodes: list[dict] | None = None, work: str = "") -> list[dict]:
    blocks = [
        {"type": "text", "text": load_prompt(persona_dir / "ariel.md")},
        {"type": "text", "text": load_prompt(persona_dir / "capabilities.md")},
        {"type": "text", "text": profile_text(profile or [], episodes) + (f"\n\n{work}" if work else "")},
    ]
    blocks[-1]["cache_control"] = {"type": "ephemeral"}
    return blocks


# How a message reached Ariel, and whether her reply will be heard. Only these values are accepted.
CHANNELS = {
    "web": "typed in the chat; your reply is read on screen",
    "web-voice": "typed in the chat; your reply is also read aloud in your voice",
    "spoken": "spoken (transcribed by speech recognition); your reply is read aloud in your voice",
    "spoken-text": "spoken (transcribed by speech recognition); your reply is read on screen",
    "voice-typed": "typed on the voice page; your reply is read aloud in your voice",
    "terminal": "typed in a terminal",
    "test": "test",
}


def turn_note(now: datetime, channel: str, recalled: list[dict] | None = None) -> str:
    """The system note appended after each user message."""
    how = CHANNELS.get(channel, CHANNELS["web"])
    note = f"Boris's local time: {now:%A %d %B %Y, %H:%M} ({now.tzname()}). Message: {how}."
    if recalled:
        note += "\nPossibly relevant from your memory:\n" + "\n".join(f"- {describe(m)}" for m in recalled)
    return note


MEMORY_ID = re.compile(r"\[m(\d+)\]")


def ids_in(messages: list[dict], system: list[dict]) -> set[int]:
    """Memory ids Ariel has already been shown in this conversation (profile and earlier notes)."""
    texts = [b["text"] for b in system] + [m["content"] for m in messages
                                           if m["role"] == "system" and isinstance(m["content"], str)]
    return {int(i) for t in texts for i in MEMORY_ID.findall(t)}
