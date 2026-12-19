# ariel

A personal AI companion that runs on my own hardware. She knows my life and projects, keeps continuity
across days, has opinions of her own, and knows when to stay quiet.

> **Ariel** is the assistant: the airy spirit of Shakespeare's *The Tempest*. She is playful, mischievous,
> loyal and clever. **Uranus** is the planet she orbits: the AI host in the Sol system. Every moon of
> Uranus is named after a Shakespeare (or Pope) character, so the whole system is British by birth.

```
                     ♅ URANUS  ·  AI host
                       V0: MacBook Air M1 8 GB  →  later: VM on Sol
                       │
     ┌────────┬────────┼─────────┬──────────┬──────────┐
   Ariel   Miranda   Oberon     Puck      Umbriel    Cordelia
  herself   memory   reasoning  initiative attention  voice (V2)
                     router     & nudges   & silence
```

> **Status:** M4 is live at `https://ariel.sol.lan`. Ariel talks, remembers, learns by herself, keeps a
> dated diary of your conversations, tidies her memory each night, and is backed up, encrypted, to Sol.
> Everything she knows is visible and editable at `/memory`. Next: M5, the two-week trial against V0's
> "done when".
> Component moons are *proposed*: each one becomes a real moon only when it becomes a separate service
> ([naming](docs/naming.md)).

## Documents

| File | What it holds |
|---|---|
| [docs/vision.md](docs/vision.md) | The original vision, in my own words. It is the source for everything else. |
| [docs/spec.md](docs/spec.md) | Product specification: characteristics, experiences, requirements, phases |
| [docs/architecture.md](docs/architecture.md) | V0 architecture: components, memory model, models and cost, interface, build order |
| [docs/decisions.md](docs/decisions.md) | Decision log: what was decided, why, and what is still open |
| [docs/naming.md](docs/naming.md) | How Ariel and Uranus fit the Sol naming convention |
| [CHANGELOG.md](CHANGELOG.md) | Project log, newest first |
| [persona/](persona/) | Ariel's character bible and current capabilities: her system prompt |
| [deploy/uranus/](deploy/uranus/README.md) | How she runs on Uranus: setup, service, everyday commands |

## Code

```
src/ariel/
  conversation/   the turn loop, what Ariel sees on each turn, her tools (recall, remember)
  memory/         Miranda: conversations, memories, hybrid search, local embeddings
  router/         Oberon: Claude calls, effort classifier
  web/            chat UI and memory inspector (OrreryOS look), login, streaming API
bench/            embeddings.py, effort.py, taste.py, taste_local.py: every model choice, measured
tests/            uv run pytest -q
```

## Interface

Ariel's pages (`/` chat, `/memory` inspector) wear the [OrreryOS](https://github.com/borismwanga/orreryos) look:
JetBrains Mono, the panel grammar (`// ARIEL.0xM13 — M4`), and the design tokens of all three palettes
(`static/orrery.css`, a copy of OrreryOS's generated `design-system/dist/tokens.css`).

| Setting | Default | What |
|---|---|---|
| `ARIEL_HOST_CODE` | `0xM13` | OrreryOS host code of the machine Ariel runs on, shown in the headers (Uranus: MacBook Air M1 13") |
| `ARIEL_PALETTE` | `a` | Default palette: `a` strict mono · `b` blue · `c` mono + signal |

The **PAL** button cycles the palette for that browser only (kept in local storage); picking the server's
palette again drops the override. Both values come from the public `GET /api/ui`, so the sign-in page is
styled too. Installed on an iPhone home screen, Ariel uses `static/apple-touch-icon.png`.

## Principles

1. **Memory and personality first.** Voice, rooms and devices are ways to reach her. They are not her.
2. **Data stays home, thoughts can travel.** Memories, documents and credentials stay on my hardware.
   Reasoning can use a cloud model under rules I control ([D3](docs/decisions.md#d3--local-first-hybrid-reasoning)).
3. **Silence is a feature.** When she's unsure whether she's being addressed, she says nothing.
4. **Suggest, explain, ask.** She asks before anything sensitive or hard to undo. I make the final decisions.
5. **The identity outlives the software.** Models and libraries will change, and Ariel stays Ariel.
