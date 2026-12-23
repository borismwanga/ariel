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
  herself   memory   reasoning  initiative attention  voice
                     router     & nudges   & silence
```

> **Status: V0 is complete and live** at `https://ariel.sol.lan` (Uranus, `192.168.1.46`).
> - Ariel talks, remembers, learns by herself, keeps a dated diary of our conversations, tidies her
>   memory each night, and is backed up, encrypted, to Sol.
> - She can search the web, and she speaks with her own voice.
> - Everything she knows is visible and editable at `/memory`.
>
> **Now:** M5, the two-week trial against V0's "done when", while voice grows.
>
> Component moons are *proposed*: each one becomes a real moon only when it becomes a separate service
> ([naming](docs/naming.md)).

## What she can do

| | |
|---|---|
| **Talk** | French, Dutch and English, mixed as I do. One consistent character ([persona/ariel.md](persona/ariel.md)). Claude Sonnet 5.5, with Opus 5.5 on request (D8), and effort chosen per message by a local classifier (D9). |
| **Remember** | Learns from what I say, asks before keeping anything sensitive, keeps changes as history, never invents a shared past (M2–M3). |
| **Keep a diary** | Each quiet conversation becomes a dated entry; "what did we talk about yesterday?" works (M4). |
| **Track projects and tasks** | She keeps my projects (status, next step, blockers, this week's focus) and tasks up to date as I talk, and starts every conversation knowing them. All visible and editable at `/work` (V1). |
| **Take initiative** | A morning brief on the phone, a weekly review on Sunday evening, and up to 3 nudges a day with a reason (an overdue task, a stalled focus project, an appointment soon); quiet hours respected, and she can decide it isn't worth it (D6). |
| **See the home lab** | Sol, the VMs, every service's probe, and weeks of alerts and available updates, read-only, from Orrery Home and Thebe (D15). |
| **Know how she's made** | Reads her own repository (code, character, docs, deploy, tests), read-only, and explains herself from the source (D14). |
| **Know my schedule** | Google, Outlook.com and Microsoft 365 calendars, read-only: private iCal addresses, or a Microsoft sign-in (optionally busy-only) for a work account that can't publish; "help me organise tomorrow" works from the real day (D13). |
| **Look things up** | Web search and page reading, with sources shown under her reply (D11). |
| **Speak and listen** | Her own designed voice, sentence by sentence as she writes; push-to-talk in any mix of FR/NL/EN (D12). |
| **Look after herself** | Nightly: diary catch-up, encrypted backup to Sol, memory consolidation; push alert on failure (D10). |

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
| [deploy/RUNBOOK.md](deploy/RUNBOOK.md) | **Rebuild or migrate Ariel** from a blank machine (macOS or a Linux VM on Sol): every step, secret and outside setting |

## Code

```
src/ariel/
  conversation/   the turn loop, what Ariel sees on each turn, her tools
                  (recall, remember, episodes; web search and fetch run server-side)
  memory/         Miranda: conversations, memories, hybrid search, local embeddings,
                  reflection, diary (episodes), nightly consolidation
  router/         Oberon: Claude calls, effort classifier
  web/            the pages and their API: chat, /memory, /voice (OrreryOS look)
    static/       commands.js (typed and spoken commands), speech.js and voice.js (her voice),
                  ears.js (push-to-talk), conversation.js (hands-free), orb.js (particle ring),
                  orrery.js and orrery.css (palettes)
  voice.py        speaking and hearing (ElevenLabs: her voice, Scribe)
  work.py         projects, tasks and their history
  calendars.py    calendars, read-only (private ICS addresses)
  graph.py        Microsoft 365 calendar by signing in (Graph, device code)
  initiative.py   morning brief, weekly review and nudges to the phone through Thebe (D6)
  selfcode.py     reading her own repository, read-only (my_code tool, D14)
  homelab.py      Sol, read-only: Orrery Home's snapshot and Thebe's alerts (D15)
  nightly.py      the 03:30 job: diary, encrypted backup to Sol, consolidation
bench/            every model choice, measured: embeddings, effort, taste tests, voice/ (tts, stt)
deploy/           uranus/ (service, nightly job, setup, restore) · sol/ (backup receiver)
tests/            uv run pytest -q   ·   node --test "tests/*.test.mjs"
```

## Interface

Ariel's pages (`/` chat, `/memory` inspector, `/work` projects, `/voice` ring) wear the [OrreryOS](https://github.com/borismwanga/orreryos) look:
OpenMono Nerd (SIL OFL 1.1), light and dark as the system is, the panel grammar (`// ARIEL.0xM13 — M4`), and the design tokens of all three palettes
(`static/orrery.css`, a copy of OrreryOS's generated `design-system/dist/tokens.css`).

| Setting | Default | What |
|---|---|---|
| `ARIEL_HOST_CODE` | `0xM13` | OrreryOS host code of the machine Ariel runs on, shown in the headers (Uranus: MacBook Air M1 13") |
| `ARIEL_PALETTE` | `a` | Default palette: `a` strict mono · `b` blue · `c` mono + signal |
| `ARIEL_VOICE_ID` | `zQzu7e27FKnjFswCra71` | Her ElevenLabs voice ("Ariel", designed by me) |
| `ARIEL_TTS_MODEL` | `eleven_v4_turbo` | ElevenLabs model for her voice |

The **PAL** button cycles the palette for that browser only (kept in local storage); picking the server's
palette again drops the override. Both values come from the public `GET /api/ui`, so the sign-in page is
styled too. Installed on an iPhone home screen, Ariel uses `static/apple-touch-icon.png`.

## Voice

Ariel speaks with her own ElevenLabs voice (D12).
- **In the chat:** **VOICE.ON** (or `/voice`) makes her read her replies aloud as she writes them. It's off
  by default and remembered per browser. `/silence` turns it off; Esc stops her mid-sentence.
- **RING** opens `/voice`, the particle ring. Following the OrreryOS rule that only data moves, it is still
  at rest, drifts along its orbit while she thinks, and is moved by her real voice while she speaks.
- **Talking to her: push-to-talk.** Hold the ring or Space on `/voice`, or hold **TALK** in the chat;
  speak; release.
  - ElevenLabs Scribe transcribes any mix of languages. It won the listening test on my own recording,
    and the system's names are given as keyterms, so "Proxmox" is no longer "Rocksmoks" (D12).
  - Talking while she speaks interrupts her.
  - The microphone is only on while held. It needs `https://ariel.sol.lan`: browsers refuse it on plain
    http.
- **Conversation mode, hands-free:** **CONVERSATION** on `/voice` (or `/converse`, or say "mode
  conversation"). Just talk.
  - Scribe realtime (`scribe_v3_live`) decides when I've finished a turn and Ariel answers. The ring
    follows the room.
  - Talking over her interrupts her. Her own voice coming back through the speakers is recognised as echo
    and ignored; headphones avoid echo entirely.
  - The browser connects with a single-use token, so the key stays on Uranus.
  - It switches itself off after 3 quiet minutes, because streamed audio is billed.
- The free ElevenLabs plan is for testing; daily voice use needs a paid plan.

## Commands

Type them in the chat or on the voice page, or **say** them with push-to-talk. Typing `/` shows the
matching ones.

| Typed | Said | Does |
|---|---|---|
| `/help` | | lists the commands |
| `/new` | "nouvelle conversation" · "new conversation" · "nieuw gesprek" | starts a new conversation |
| `/deep [message]` | "réfléchis bien …" · "think carefully …" · "denk goed na …" | the deep model (Opus) for one message. The phrases work typed too. |
| `/stop` or **Esc** | "stop" · "arrête" · "hou op" | stops the reply in progress (not saved) |
| `/silence` · `/voice` | "silence" · "tais-toi" · "stil" / "parle" · "speak" | her voice off and on |
| `/converse` | "mode conversation" · "conversation mode" · "gespreksmodus" | hands-free conversation on and off (voice page) |
| `/palette a\|b\|c\|reset` | | colours in this browser |
| `/memory` | | opens the memory page |
| `/work` | | opens projects and tasks |
| `/status` | | model, effort, memory counts, host, palette |

Spoken commands count only as the whole utterance. `//text` sends a message that starts with `/`.

## Principles

1. **Memory and personality first.** Voice, rooms and devices are ways to reach her. They are not her.
2. **Data stays home, thoughts can travel.** Memories, documents and credentials stay on my hardware.
   Reasoning can use a cloud model under rules I control ([D3](docs/decisions.md#d3--local-first-hybrid-reasoning)).
3. **Silence is a feature.** When she's unsure whether she's being addressed, she says nothing.
4. **Suggest, explain, ask.** She asks before anything sensitive or hard to undo. I make the final decisions.
5. **The identity outlives the software.** Models and libraries will change, and Ariel stays Ariel.
