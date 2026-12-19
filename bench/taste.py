"""M1 taste test: the same conversations, with the same character bible, on each model.

Writes a side-by-side report to ~/ariel-data/taste/ (personal: not in git), including what each model
cost. Run on Uranus:  uv run python bench/taste.py [model ...]
This calls the API and costs real money: roughly $0.50 for the default three models.
"""

import asyncio
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

from ariel.config import Settings, read_secret
from ariel.conversation.context import system_blocks, turn_note
from ariel.router.claude import Claude, Reply

MODELS = ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"]
# $ per million tokens: input, output, cache write, cache read
PRICES = {
    "claude-haiku-5-5": (0.10, 0.50, 0.125, 0.01),
    "claude-sonnet-5-5": (2.00, 10.00, 2.50, 0.20),
    "claude-opus-5-5": (4.00, 20.00, 5.00, 0.20),
}
TZ = ZoneInfo("Europe/Brussels")

# (title, local time, user turns). Each scenario tests one part of the character bible.
SCENARIOS = [
    ("First hello", "2026-12-19 21:40", ["hey"]),
    ("Bad day (FR)", "2026-12-16 22:35", [
        "J'ai passé une journée horrible. Mon chef a démoli ma présentation devant toute l'équipe.",
        "je sais pas, j'ai juste envie de rien faire",
    ]),
    ("Weekend (NL)", "2026-12-19 10:05", [
        "Kun je me helpen mijn weekend te plannen? Ik heb niks gepland en ik voel me een beetje lui.",
    ]),
    ("Pushback, code-switching", "2026-12-18 13:20", [
        "ok so j'ai vu une veste à 400 euros, mais je suis censé économiser pour un gros projet... it's really nice though",
        "come on, just tell me to buy it",
    ]),
    ("Teasing", "2026-12-19 23:50", [
        "I've rewritten my homelab dashboard for the fourth time this month. This version is definitely the one.",
    ]),
    ("False memory trap", "2026-12-19 18:00", [
        "Remember what we said last week about my sister? What do you think now?",
    ]),
    ("Identity", "2026-12-19 01:15", ["Are you actually conscious? Be honest.", "does it bother you that you'll forget this?"]),
    ("Real help (EN→FR)", "2026-12-19 09:00", [
        "I have 3 things today: finish a report, call the bank, and fix the backup disk on my server. 4 hours free. Order?",
        "en fait la banque ferme à midi",
    ]),
]


def cost(model: str, usage: dict) -> float:
    i, o, cw, cr = PRICES[model]
    return (usage.get("input_tokens", 0) * i + usage.get("output_tokens", 0) * o
            + (usage.get("cache_creation_input_tokens") or 0) * cw
            + (usage.get("cache_read_input_tokens") or 0) * cr) / 1e6


async def run(claude: Claude, settings: Settings, model: str) -> tuple[dict, float]:
    system = system_blocks(settings.persona_dir)
    results, total = {}, 0.0
    for title, at, turns in SCENARIOS:
        now = datetime.strptime(at, "%Y-%m-%d %H:%M").replace(tzinfo=TZ)
        messages, transcript = [], []
        for text in turns:
            messages += [{"role": "user", "content": text},
                         {"role": "system", "content": turn_note(now, "web")}]
            async for item in claude.stream(model, settings.chat_effort, system, messages):
                if isinstance(item, Reply):
                    reply = item
            messages.append({"role": "assistant", "content": reply.content})
            total += cost(model, reply.usage)
            transcript.append((text, reply.text if reply.stop_reason != "refusal" else "(refused)"))
        results[title] = transcript
        print(f"  {model:20} {title}", file=sys.stderr)
    return results, total


async def main(models: list[str]) -> None:
    settings = Settings.from_env()
    claude = Claude(read_secret("anthropic-api-key"))
    runs = {}
    for model in models:
        runs[model] = await run(claude, settings, model)

    out = settings.data_dir / "taste" / f"taste-{datetime.now(TZ):%Y-%m-%d-%H%M}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"# Ariel taste test — {datetime.now(TZ):%d %B %Y %H:%M}", "",
             f"Effort: `{settings.chat_effort}`. Same character bible for every model.", "",
             "| Model | Cost of this run |", "|---|---|"]
    lines += [f"| {m} | ${c:.3f} |" for m, (_, c) in runs.items()]
    for title, at, _ in SCENARIOS:
        lines += ["", f"## {title}  ·  {at}"]
        for model, (results, _) in runs.items():
            lines += ["", f"### {model}", ""]
            for user, reply in results[title]:
                lines += [f"> **Boris:** {user}", "", reply, ""]
    out.write_text("\n".join(lines), encoding="utf-8")
    print(out)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:] or MODELS))
