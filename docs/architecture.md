# V0 architecture

Status: **proposal for agreement.** V0 is "she knows me" ([spec](spec.md#phases)): text conversation,
a consistent character, and a memory I can see and correct, running on Uranus.

This document explains the *shape* of the system and the reasoning behind each piece. Libraries are
named where the choice matters, and nothing is installed yet.

## 1. The shape

```
  Earth · iPhone · iPad
        │  https://ariel.sol.lan  (LAN, or Tailscale away from home)
        ▼
  Io (NPM on Jupiter) ── TLS with the *.sol.lan certificate
        │
        ▼
 ♅ URANUS (MacBook Air M1, 8 GB, FileVault on)
 ┌─────────────────────────────────────────────────────────────────┐
 │  ARIEL service (one Python process, launchd)                    │
 │                                                                 │
 │   web ── chat UI + memory inspector (PWA)                       │
 │    │                                                            │
 │   conversation loop ── persona (character bible, from git)      │
 │    │        │                                                   │
 │    │      MIRANDA (memory) ── SQLite: memories, episodes,       │
 │    │        │                   conversations, audit log        │
 │    │        │                   + full-text and vector search   │
 │    │        └── embeddings ── Ollama (local, multilingual)      │
 │    │                                                            │
 │   OBERON (router + travel policy) ──────────────► Claude API    │
 └──────────────────────────────────────────────────── (stateless) ┘
        │ nightly
        ▼
  encrypted backup → Sol (later: Saturn)
```

**One process, not microservices.** On 8 GB and with one user, separate services only add moving parts.
Miranda and Oberon are *modules* with clear boundaries, so each can become its own service (and its
own moon) later without a rewrite.

**Native, not Docker.** Docker on macOS runs a Linux VM, which costs about 1–2 GB of RAM for nothing
here. When Uranus moves to Sol it becomes a container there, and the code doesn't change.

## 2. What happens in one turn

### Read path: what Ariel knows when she answers

Each request to the model is built in layers, from the most stable to the most volatile:

| # | Layer | Changes | Notes |
|---|---|---|---|
| 1 | **Character bible** (`persona/ariel.md`) | When I edit it | Who she is. Cached. |
| 2 | **Core profile** | Nightly | A short, current portrait of me: identity, life, active projects, priorities, and how to behave with me (procedural memories). Generated from memory and cached. |
| 3 | **Conversation so far** | Each turn (append-only) | Long threads are compacted rather than cut. |
| 4 | **This turn's context** | Each turn | Date, time and day; the memories and past episodes relevant to *this* message (hybrid search); anything new since we last talked. Added as a message, never by editing layers 1–2. |
| 5 | **My message** | | |

Why this order: layers 1–2 are identical on every turn, so prompt caching makes them almost free and
fast. Layer 4 is where continuity comes from: Ariel doesn't carry everything, she *recalls* what's
relevant, as a person does. Keeping history append-only is also a requirement of the current Claude
models.

Ariel also gets a **`recall` tool**, so she can search her memory or reread a past conversation when
the first pass didn't bring up enough ("what did we decide about the server, last month?").

### Write path: how she learns

After each exchange, in the background so it never slows down the reply:

1. **Reflection.** A model call reads the new exchange together with the existing memories it might
   touch, and returns structured operations: *create*, *supersede*, *confirm* or *nothing*. Each
   operation carries a type, content, the entities involved, sensitivity, stability, confidence, and
   the message it came from.
2. **Policy (code, not the model)** decides what happens to each operation:
   - Something I said explicitly ("remember that…", "I changed projects") → **active** right away, and
     shown in the *recently learned* feed.
   - Inferred, low sensitivity, high confidence → **active**, shown in the feed.
   - Inferred and sensitive, or low confidence → **proposed**, waiting in the approval queue.
   - A change → the old memory gets an end date and a link to the one that replaces it. **Nothing is
     overwritten.**
3. **Episodes.** When a conversation goes quiet (about 30 min), it's summarised into an episodic
   memory with its date and topics. That is how "what was I working on yesterday?" gets answered.

**Nightly consolidation** (batch, half price): merge duplicates, flag contradictions for me, let
volatile memories that have gone stale fade, and regenerate the core profile.

## 3. Memory model (Miranda)

One SQLite database. It holds:

| Table | Holds |
|---|---|
| `memories` | One row per memory: `type` (episodic / semantic / procedural), `content`, `status` (proposed / active / superseded / rejected / deleted), `valid_from`, `valid_to`, `superseded_by`, `stability` (core / stable / volatile), `sensitivity`, `confidence`, `confirmed_by_me`, `tags` (e.g. `work`), `source` (conversation / inference / later: calendar, mail…) |
| `entities` | People, projects, places and organisations, each linked to its memories. "The server migration" is one thing, however I phrase it. |
| `conversations`, `messages` | Full history, which is the evidence behind every memory |
| `memory_events` | Audit log: who or what created, changed, approved or deleted each memory, and when |
| search indexes | FTS5 (keywords, exact names) + sqlite-vec (meaning). Search uses both, because names need exact matching and ideas need semantic matching. |

**Delete means delete.** A memory I delete is removed along with its search entries, and the audit log
keeps only *that* something was deleted, not what.

**Embeddings stay local.** They are computed by Ollama on Uranus with **`embeddinggemma`** (300M
parameters, 768 dimensions, about 0.7 GB of RAM when loaded). Searching my memories never sends them
anywhere. French, Dutch and English land in the same space, so a memory recorded in French is found
from an English question.

It was chosen by a benchmark on Uranus ([bench/embeddings.py](../bench/embeddings.py), 2026-12-19): 23
memories, 24 questions, mostly asked in a different language from the memory, plus code-switching and
look-alike distractors (mother/sister, old/new billing system, tea/coffee).

| Model | Correct first | Query time | RAM | Avg. gap right vs best wrong |
|---|---|---|---|---|
| **embeddinggemma** | **24/24** | **27 ms** | 0.69 GB | **0.229** |
| bge-m3 | 24/24 | 44 ms | 0.69 GB | 0.169 |
| qwen3-embedding 0.6b | 22/24 | 42 ms | 1.23 GB | 0.122 |

It's a small test. It runs again at M2 on real memories, and switching models only means
re-embedding the database.

## 4. Character (the bible)

`persona/ariel.md` is versioned in git, so her personality has a history and can be reviewed and
reverted like code. It covers:

- Who she is: a native Brit, fluent in French and Dutch, an AI and open about it.
- Voice and humour: what she teases about, and what she never jokes about.
- Tone by situation: relaxed, focused, stressed, low.
- How she disagrees: once, with reasons, then she helps.
- Values and limits, including healthy companionship.
- Language behaviour: she mirrors me and defaults to English.
- Example exchanges in all three languages. These do more for consistency than adjectives.

I'll draft it, and the user shapes it. It's the most personal file in the project.

## 5. Reasoning (Oberon) and cost

Prices per million tokens, input / output:

| Model | Input | Output |
|---|---|---|
| Opus 5.5 | $4 | $20 (cached input $0.20) |
| Sonnet 5.5 | $2 | $10 (cached input $0.20) |
| Haiku 5.5 | $0.10 | $0.50 |

A conversation turn is about 6K cached tokens plus about 6K fresh ones in, and about 1.2K out (thinking
included).

**Decided ([D8](decisions.md#d8--conversation-model-sonnet-55)): conversation on Sonnet 5.5**, with Opus
5.5 on demand. The tiers below were the options.

| Tier | Conversation | Reflection | Nightly (Batch, half price) | 10 turns/day | 30 turns/day |
|---|---|---|---|---|---|
| Premium | Opus 5.5 | Opus 5.5 | Opus 5.5 | ~$20 / month | ~$60 / month |
| **Balanced (recommended)** | **Sonnet 5.5**, with Opus 5.5 on demand | **Haiku 5.5** | **Sonnet 5.5** | **~$10 / month** | **~$27 / month** |
| Budget | Haiku 5.5 | Haiku 5.5 | Haiku 5.5 | ~$1 / month | ~$3 / month |

**Why I recommend Balanced:**
- **Conversation on Sonnet 5.5** costs half of Opus, and it is strong at natural, multilingual
  conversation. When a question needs deep reasoning (a hard decision, a plan with trade-offs), Oberon
  sends *that turn* to Opus 5.5, either when Ariel judges it worthwhile or when I ask her to "think
  carefully". The escalated turn costs more, because each model has its own cache.
- **Reflection on Haiku 5.5** is about 40× cheaper. Extracting facts into a fixed structure suits it.
  Its mistakes are contained, because inferred and sensitive memories go through the approval queue, and
  the nightly Sonnet pass reviews the day's memories.
- **The Budget tier** is almost free, but personality is the product, and that is where the smallest
  model shows its limits first.

**Decided by testing, not by price list.** M1 includes a *taste test*: the same character bible and the
same set of conversations (French, Dutch, English, code-switching, teasing, disagreement, a bad day)
run on Haiku, Sonnet and Opus. I pick by feel, and the tier changes if Sonnet doesn't hold her
personality.

These are estimates. Real usage is measured from the first week, and Oberon enforces a monthly cap.

| Job | Model | Effort |
|---|---|---|
| Conversation | Sonnet 5.5 (`claude-sonnet-5-5`) | low–medium |
| Hard turns | Opus 5.5 (`claude-opus-5-5`) | medium–high |
| Reflection | Haiku 5.5 (`claude-haiku-5-5`), structured output | low |
| Nightly consolidation | Sonnet 5.5, Batch API | medium |
| Embeddings | local, on Ollama (see [§3](#3-memory-model-miranda)) | — |

**What travels and what doesn't** (D3):
- What I type in a conversation goes to the model by nature.
- The travel policy governs **stored memories** that get recalled into a turn:

| Sensitivity | Default | Examples |
|---|---|---|
| `normal` | travels | projects, preferences, plans |
| `personal` | travels | relationships, moods, finances in general terms |
| `private` | travels only if the turn is about it | health, exact finances |
| `sealed` | **never** travels; Ariel can say it exists but can't reason over it in the cloud | anything I seal myself |

The `work` tag gets its own switch. **Data retention:** the API doesn't train on what is sent. Anthropic
keeps API data for a limited period under its standard terms; zero retention is an organisation-level
agreement, not something a personal account gets. The current terms will be checked in the Console
before the first key is created.

## 6. Interface

**A web app at `https://ariel.sol.lan`, installable as an app (PWA) on the iPhone, iPad and Earth.**
- One interface for every device, with replies streamed as she writes them.
- Pages: **Chat**, **Memory** (search, filter, edit, delete, approve), **Learned** (recent feed), and
  **Settings** (travel rules, budget).
- Styled with OrreryOS.
- **Away from home:** through Tailscale, which already routes the LAN through Sol.
- **Access:** login on top of LAN/Tailscale-only exposure. Behind Io with the existing `*.sol.lan`
  certificate. The iPhone and iPad must trust the mkcert root CA, which installing the app requires.

Rejected for V0:
- **Telegram or WhatsApp bots:** every message would pass through a third party's servers, which
  breaks "data stays home".
- **A native iOS app:** a lot of work for little gain over a PWA at this stage.

Nudges (V1) will use Thebe (ntfy).

## 7. Running on Uranus

| Item | Choice |
|---|---|
| Language | Python 3.12, managed with `uv`. It has the best ecosystem for this work, and `uv` is already installed. |
| Service | `launchd` agent that starts at boot and restarts on crash |
| Code | Git clone of this repo at `~/ariel`, updated with `git pull` |
| Data | `~/ariel-data/` (database, logs). Never in git, covered by FileVault. |
| Secrets | `~/ariel-data/secrets.env`, mode 600, on the FileVault disk. The Keychain was tried and dropped: it's locked in SSH sessions, and Uranus is run over SSH. |
| Backups | Nightly SQLite snapshot, encrypted (`age`), copied to Sol. Restore is tested. |
| Monitoring | Health endpoint watched by Callisto (Uptime Kuma); a card in Orrery Home |

**RAM budget:**

| Item | RAM |
|---|---|
| macOS and the base system | about 3.5 GB |
| Ariel | about 0.3 GB |
| `embeddinggemma` | about 0.7 GB, while loaded |

That leaves about 3.5 GB free. A local chat model (`qwen3:4b`, 2.5 GB) would push the machine into swap,
so it is **not part of V0**. A local "private mode" is a later option.

## 8. Repo layout

```
persona/ariel.md        character bible
src/ariel/
  conversation/         the loop, context assembly
  memory/               Miranda: store, search, reflection, consolidation, policy
  router/               Oberon: model calls, travel policy, budget
  web/                  API + UI
deploy/uranus/          launchd plist, backup script, setup notes
tests/                  includes conversation tests: "does she still know X after Y?"
docs/
```

## 9. Build order inside V0

| Step | Delivers | I can… |
|---|---|---|
| **M1 · Voice** | Service, chat UI, character bible, streaming replies, conversations stored | talk to Ariel and judge her personality |
| **M2 · Recall** | Memory store, search, core profile, the read path | tell her things by hand and see them used |
| **M3 · Learning** | Reflection, supersession, approval queue, memory inspector | teach her by talking, then inspect and fix |
| **M4 · Continuity** | Episodes, nightly consolidation, backups, monitoring | ask "what did we talk about yesterday?" |
| **M5 · Trial** | Two weeks of real use against the V0 *done when* | decide what V1 needs |

M1 is deliberately memory-less. The character has to feel right before she remembers anything,
because memory makes a bad personality worse, not better.
