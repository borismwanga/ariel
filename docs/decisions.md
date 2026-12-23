# Decisions

Each decision records what was decided, why, and what is still open. Status is **decided**, **proposed**
(awaiting agreement) or **open**.

## D1 · Name: Ariel, on Uranus
**Decided 2026-12-19.** The assistant is **Ariel**, a moon of **Uranus**, the AI host planet in the Sol
system. The full reasoning is in [naming.md](naming.md).

## D2 · Language and persona
**Decided 2026-12-19.**
- **Default language:** English.
- **Mirroring:** she replies in whatever language I speak (French, Dutch or English), including when I
  switch mid-conversation. I never choose a language manually.
- **Persona:** a native British woman who is fluent in French and Dutch. Her character, humour and
  references are British in every language. She doesn't become a different person when she switches.
- **Consequences for voice (V2):** one voice that speaks all three languages, i.e. cross-lingual TTS with
  a British identity. This is harder than three separate voices and has to be tested early. Speech
  recognition has to handle code-switching within a single sentence.

## D3 · Local-first, hybrid reasoning
**Decided 2026-12-19.** The rule is: **data stays home, thoughts can travel.**

The tension: all personal data must stay local, but local models are not accurate enough for the
reasoning and personality we want. On an M1 with 8 GB, the largest model that fits next to everything
else is small (about 3–4B parameters, quantized). That size is good for helpers and not good enough to be
Ariel's mind.

Proposed design:
1. **Everything stored is local.** Memory, documents, the indexes over them, integration tokens and
   conversation history all stay on Uranus. Nothing is synced to any cloud.
2. **The cloud model is stateless.** For each turn, a local gatekeeper (Oberon) builds the *minimum*
   context that turn needs and sends it. The provider never receives the full memory. API data is not
   used for training. Anthropic keeps it for a limited period under its standard terms; zero retention is
   an organisation-level agreement, not available to a personal account (see
   [architecture §5](architecture.md#5-reasoning-oberon-and-cost)).
3. **Sensitivity tags decide what can travel.** Each memory has a sensitivity level, and I decide which
   levels may leave the house (for example, *health* never does). When a topic can't travel, Ariel thinks
   locally and says so.
4. **Local models do the housekeeping:** embeddings, search, language detection, routing, and the first
   pass at classifying memories.
5. **Switching to local later is a configuration change.** When the hardware allows it (for example, a
   GPU on Sol), Oberon routes more to local models without changing anything else.

This replaces the original order, "local first, hybrid later". On this hardware, a purely local V0 would
make Ariel feel like a weaker product than she is, so reasoning is hybrid from day one, with the data
rules above.

**Open:** which cloud provider and model, the default travel rules per sensitivity level, and a monthly
budget.

## D4 · V0 host: MacBook Air M1 8 GB = Uranus
**Decided 2026-12-19.**
- The MacBook is dedicated to Ariel and takes the name **Uranus** (hostname `uranus`, DNS `uranus.sol.lan`).
- **IP: `192.168.1.46`**, a router reservation for the Mac's real Wi-Fi MAC `10:B5:88:6D:DD:A1`, with
  *Private Wi-Fi Address* off. DNS `uranus.sol.lan` (AdGuard rewrite). SSH: `boris@uranus.sol.lan`, key
  only.
  - Until 2026-12-20 the Mac was at `.48`. A rotating private Wi-Fi MAC gave it a new IP on every
    restart and made the reservation impossible.

### Survey (2026-12-19, read-only)

| Item | Found | Needed for Uranus |
|---|---|---|
| Name | `Boriss-MacBook-Air` | `uranus` |
| macOS | 27.0, build `26A5406e` (beta) | A stable release. A beta OS on an always-on host is a risk. |
| Chip / RAM | Apple M1, 8 GB, about 60 % free at idle | Fine for V0 with cloud reasoning and a small local helper model |
| Disk | 228 GB, 89 GB free | OK |
| Power | AC, battery 100 %. `sleep 1`, held off only by other processes. Amphetamine installed. | `sleep 0` on AC, `autorestart 1` after power loss, and a battery charge limit |
| SSH | Works with a key. Server config is default, so passwords are also accepted. | Key only |
| Firewall | Off | On, with an allowlist for Ariel's ports |
| Tools | `git`, system Python 3.9, Python 3.14. Homebrew at `/opt/homebrew`, not on the PATH of SSH sessions. Node through nvm. | To decide when the architecture is set |
| Already present | Ollama.app, Open WebUI.app, **`openclaw-gateway` running**, Tailscale, Parsec, Citrix Workspace, Brave, VS Code, Claude.app | Clean base (see below) |

### Clean base (2026-12-19)
I decided on a clean base. Removed:
- **OpenClaw:** gateway LaunchAgent, npm packages (`openclaw`, `clawhub`, `clawdhub`), `~/.openclaw`
  (config, memory, workspace, credentials) and its logs.
  ⚠ Deleting the config does **not** revoke the Telegram bot token or the Anthropic credentials it
  held. Revoke both at the source.
- **Open WebUI:** the desktop app, the pipx venv with its data, the launcher and the secret key.
- **Brave:** the app, profiles, caches, preferences, HTTP storage, the keychain item and the installer DMG.
- **Citrix Workspace:** everything, including the app, 11 launchd services, system folders, pkg
  receipts and user data. The system part was removed by `uranus-setup-1.sh`, run with `sudo` (verified:
  nothing left).

The same script renamed the Mac: ComputerName `Uranus`, LocalHostName and HostName `uranus`.
`uranus.sol.lan` resolves to Uranus through AdGuard (now `192.168.1.46`, see above).

### Hardening
`uranus-setup-2.sh` (run with `sudo`, deletes itself afterwards):
- **Power:** never sleep on AC, no disk sleep, Power Nap off, Wake-on-LAN on. `disablesleep 1` keeps it
  awake with the lid closed. The display sleeps after 5 minutes. `autorestart` is not supported on
  MacBooks, but the battery rides through short power cuts.
- **Firewall:** on, with signed apps allowed (sshd, Tailscale, Parsec). Stealth mode off so Uptime Kuma
  can ping it.
- **SSH:** keys only, via `/etc/ssh/sshd_config.d/000-uranus.conf`. The config is validated with
  `sshd -t` and reverted if invalid. `authorized_keys` holds only Earth's key; a broken duplicate line
  was removed (backup `~/.ssh/authorized_keys.bak-2026-12-19`). The iPhone and iPad need their own keys
  before they can SSH in.

**FileVault and restarts.** FileVault is on, which is right for a machine holding Ariel's memory. The
catch: after *any* restart, the Mac waits at the unlock screen. SSH, Ollama and Ariel stay down until
someone types the password on the Mac itself.
- **Planned restarts** (updates): use `sudo fdesetup authrestart`, which unlocks once, automatically.
- **Unplanned restarts:** rare, because the battery covers power cuts, but Ariel stays offline until I
  unlock the Mac in person. Uptime Kuma will alert me.

I accept this trade-off: encryption at rest matters more than unattended recovery.

**Ollama must start without a login session.** Ollama.app only starts when a user logs into the
desktop. In the deployment step it gets its own `launchd` service.

Not done: a battery charge limit. The Mac stays plugged in, and Optimized Battery Charging is the
fallback. AlDente would add a hard limit if battery health becomes a concern.

Kept: **Ollama**, a candidate runtime for the local helper model (D3); Tailscale, which will be Ariel's
way in from the iPhone and iPad; Parsec; VS Code; Claude.app.

- Requirements for an always-on laptop: keep it plugged in with charge limiting for battery health, set
  it not to sleep on power, run SSH with a key only, and make sure it restarts cleanly after a power cut.
- **Later:** Uranus moves to a VM on Sol. The name stays and only the hardware changes.
- From Uranus, Ariel can reach the other machines: Earth (SSH already exists), Sol and its VMs
  (read-only first), the iPhone and the iPad.

## D5 · Integrations
**Decided in scope, order proposed, 2026-12-19.**

| Source | Personal | Work | First access |
|---|---|---|---|
| Google (Gmail, Calendar, Drive) | ✓ | | read-only |
| Microsoft 365 (Outlook mail, Calendar, OneDrive) | ✓ | ✓ | read-only |
| Earth (main PC) | ✓ | ✓ | read-only status, then actions on approval |
| iPhone, iPad | ✓ | ✓ | chat and notifications first |
| Sol, Jupiter, VMs | ✓ | | read-only telemetry |

Proposed order: **calendars → tasks and notes → mail → documents → devices**. Calendars bring the most
continuity for the least risk.

### Work account (Microsoft 365)

The employer's tenant may block or require approval for third-party apps, and work data on a personal
AI may break company policy.

**Rejected: visual access** (Ariel reads a logged-in Outlook web or Citrix session from the screen).
It would technically work, but:
- It doesn't solve the policy question. The issue is work data reaching a personal system and a cloud
  model, not the route it takes.
- It sends *more* data out: whole screenshots instead of chosen fields.
- It can look like getting around IT controls.
- It is fragile: sessions expire, MFA and conditional access get in the way, and layouts change.

**Proposed for V1: I am the bridge.**
1. **Free/busy only:** if the tenant allows it, publish the work calendar as a free/busy feed. Ariel
   sees *when* I'm busy and never *what*. That is enough for planning.
2. **What I tell her:** work context comes from conversation, plus anything I choose to paste or share.
   I decide item by item.
3. **A `work` tag on memories:** work-sourced memories can have their own travel rule (D3) and can be
   wiped as one block.
4. **Ask IT.** If they approve proper access, it replaces 1–2.

## D6 · Initiative: both briefs and nudges
**Decided 2026-12-19.** Ariel uses scheduled moments (a morning brief and a weekly review) *and*
occasional spontaneous nudges.

Proposed defaults, to tune with use:
- At most 3 unsolicited nudges per day, and no nudges during quiet hours (22:00–08:00).
- Each nudge must say *why now*.
- Phone notifications go through **Thebe** (ntfy), which already exists on Jupiter.

**Built 2026-12-23** (`src/ariel/initiative.py`, codename Puck):
- **Code decides when, Ariel decides the words.** Reasons are computed, not guessed: an overdue task
  (once a day), a task due today after 15:00, a focus project untouched for 5 days (once a week), an
  appointment starting in 30–75 minutes. Ariel writes each one with her full character and memory, or
  answers SKIP; a declined reason isn't asked again.
- **Limits in code:** at most 3 nudges a day (`ARIEL_MAX_NUDGES`), none in quiet hours
  (`ARIEL_QUIET_HOURS`, 22:00–08:00), never the same reason twice.
- **The brief** goes out once, between 07:30 (`ARIEL_BRIEF_TIME`) and noon. If Ariel was down all
  morning it's skipped: a brief at 15:00 is noise. Quiet hours don't apply to it, because it is
  expected.
- **Language:** whichever Boris has written in most lately (French, Dutch, English), English when unclear
  (D2).
- **Everything sent is kept** (`notifications` table, so it's in the backup). A new conversation's
  system prompt lists what she already sent today.
- **Delivery:** Thebe topic `ariel` (`ARIEL_NOTIFY_URL`), tapping opens `https://ariel.sol.lan`.
  Thebe forwards only a message id upstream for Apple's push, so the text stays home.
- **Cost:** one Sonnet call per brief and per considered nudge, about $0.01 each.
- **The weekly review** (built the same day): Sunday from 18:00 (`ARIEL_REVIEW_TIME`, e.g. `sun 18:00`)
  until quiet hours, once per ISO week. Ariel gets facts, not a judgement: tasks done in the last 7 days,
  project notes, active projects and how long since they moved, tasks due in the next 7 days, next week's
  calendar, and this week's diary entries (only those that may travel, as in the system prompt).

## D14 · Ariel can read how she is made
**Decided 2026-12-23**, at Boris's request ("give her read access of how she is made").

- **The `my_code` tool reads her whole repository**, read-only: list, read (with line numbers, in
  pieces of 24,000 characters), search (a word or regex, file:line).
- **Limits in code** (`src/ariel/selfcode.py`):
  - only `src`, `persona`, `docs`, `deploy`, `tests`, `bench`, plus README, CHANGELOG and pyproject;
  - no hidden folders, caches or environments, and no file whose name looks like a secret (`.env`,
    key, token, credential, identity);
  - text files only, never a write.
- Her secrets and memories aren't in the repository (`~/ariel-data`), so the tool can't reach them.
  Path tricks (`../`) are refused.
- **Why:** she explains herself from the source instead of guessing, and can point at the exact file
  when Boris wants to change something. She still can't change herself: Boris edits the bible and the
  code.
- `about_me` stays as the quick way to read the four main docs.

## D15 · The home lab, read-only, through what already exists
**Decided 2026-12-23** (V1, `src/ariel/homelab.py`).

- **Sources:**
  - **Orrery Home's snapshot** (`http://192.168.1.41:3012/api/snapshot`): display only, no login. Sol,
    the VMs and PCs, and every service's probe.
  - **Thebe** topics `sol-alerts` (Uptime Kuma) and `sol-updates` (Diun).
- **No new key, no new access:** Ariel sees exactly what the dashboards show, through GET requests only.
  Proxmox, Portainer and Orrery Control's actions stay out of reach.
- **History:** Thebe keeps messages 12 hours, so the server copies them every 5 minutes into
  `homelab_events` (kept once by ntfy id, and in the nightly backup). That answers "what went down this
  week?" (up to 31 days at a time).
- **Honesty:** when Orrery reports a source it can't see (on 2026-12-23: Kuma off, Portainer no
  signal), Ariel says so instead of concluding that everything is fine.
- **Not now:** memory and storage figures (Orrery Home currently sends 0) and container lists. If
  needed, the next step is a direct **read-only** Proxmox token (`ariel@pve`, PVEAuditor), like
  Homepage's and Orrery's.

## D8 · Conversation model: Sonnet 5.5
**Decided 2026-12-19.** Ariel talks on **Claude Sonnet 5.5** (`low` effort). THINK.DEEP sends a single
turn to Opus 5.5 at `medium`.

- **Evidence:** taste test 1 (cloud) and the local taste test, both in `~/ariel-data/taste/` on Uranus.
  - Opus held the character best.
  - Sonnet was good, at about half the cost.
  - Haiku copied the bible's example lines and invented a detail.
- **Local models on 8 GB fail as Ariel.**
  - `gemma3:4b` invented a shared past and copied example lines.
  - `qwen3.5:4b` was slow (10.8 s median), mishandled languages, was sometimes rude, and used 4.3 GB.
- **What runs where in V0/V1:**
  - Local: storage, memory search, travel rules and routing.
  - Cloud: every word she writes.
  - A local conversation lane waits for the hardware upgrade and has to pass the same taste test.
- **Reviewed again** after the M2 trial, once real costs and real conversations exist.

## D9 · Ariel chooses her own effort
**Decided 2026-12-19.** A local classifier in Oberon (`src/ariel/router/effort.py`) reads each message
before Ariel answers and sets her effort.

| Level | For | How it's chosen |
|---|---|---|
| `low` | chat | messages of 3 words or fewer, or nearest examples |
| `medium` | tasks and advice | nearest examples, or any message over 600 characters |
| `high` | big decisions and analysis | nearest examples, or "think carefully" / "réfléchis bien" / "denk goed na" |

- **Nearest examples** compares the message with about 50 example messages in French, Dutch and English,
  using `embeddinggemma` (local, about 30 ms, free).
- **Measured:** 28/28 right on unseen messages (`bench/effort.py`).
- **One model with varying effort, not several models:** one consistent Ariel and one warm cache.
  Effort changes ride in the history as per-message effort messages (beta), so the cache survives them.
- **THINK.DEEP** still sends one turn to Opus.
- **After the hardware upgrade,** the same classifier gets a `local` lane for light chat, if a local model
  passes the taste test.

**Kept on Uranus:** `embeddinggemma` only. `gemma3:4b` and `qwen3.5:4b` were deleted after failing the
local taste test.

## D10 · Backups: encrypted on Uranus, stored on Sol, key held by Boris
**Decided 2026-12-19.**
- **Nightly** (03:30): an SQLite snapshot, integrity-checked, then encrypted with `age` to Boris's
  public key, then piped to Sol. Sol keeps 30 copies; Uranus keeps the last 3 encrypted copies.
- **Neither Uranus nor Sol can decrypt.** The private key lives on Earth, and Boris keeps a copy in a
  password manager. Losing it means losing every backup. That's the price of a backup nobody else can
  read.
- **Sol accepts uploads only through a forced-command key.** It can't open a shell, can't forward, can't
  choose a file name, and the receiver refuses anything that isn't age-encrypted.
- **Restore is tested**, not assumed (procedure in `deploy/uranus/README.md`).
- **Later:** Saturn (TrueNAS) becomes the target when it exists. Sol's single NVMe is not a long-term
  backup medium.

## D11 · Internet access: basic web search and fetch
**Decided 2026-12-20.** Ariel can search the web and read pages. Both are Claude API server tools, run by
Anthropic, with no infrastructure here.
- **The basic versions** (`web_search_20250305`, `web_fetch_20250910`), not the newer dynamic-filtering
  ones, chosen by measurement (4 questions, EN/FR/NL):

  | | Newer (`_20260209`) | Basic |
  |---|---|---|
  | Searches per question | 3–7 | 1 |
  | Rejected searches | some | none |
  | Formal citations | none | yes |
  | Answers | one stale, one failed | all correct |

  When every search failed, Ariel said so and didn't invent anything.
- **Limits per message:** 5 searches, 3 pages (each capped at 20k tokens).
- **Location sent:** approximate only (country BE, timezone).
- **Privacy:** her searches leave the house, so the character rules forbid private details or memories
  in queries. Live check: the queries contained nothing personal.
- **Prompt injection:** web text is information, never instructions (capabilities).
- **Visible:** SEARCHED / READ lines, and SOURCES links (http/https only) under her reply.
- **Not for choosing her voice:** she can't hear audio. She wrote her own voice brief instead.

## D12 · Voice: ElevenLabs for hearing and speaking
**Decided 2026-12-20.** Uranus's 8 GB can't carry voice models next to everything else, so voice is in
the cloud (Boris's choice), and local engines were tested to be sure.

- **Hearing: ElevenLabs Scribe v3.** Measured on Boris's own 89 s recording of 15 code-switching phrases
  (`bench/voice/stt.py`):

  | Model | Word error rate | Time |
  |---|---|---|
  | **Scribe v3** | **20.4 %** | **4.9 s** |
  | Whisper large-v3-turbo (local) | 50.0 % | 32.9 s |
  | Parakeet v3 (local) | 59.7 % | 6.0 s |

  - Whisper translated Dutch and English into French and looped at the end. Parakeet turned French and
    Dutch into phonetic English. Neither is usable for Boris's mixed speech.
  - Scribe's remaining errors are mostly numbers written as digits (not real errors) and system names
    (Proxmox → "Rocksmoks", Sol → "Seoul"). Those go in `keyterms`.
  - Conversation mode will use `scribe_v3_live` (realtime WebSocket).
- **Speaking: a voice Boris designed on ElevenLabs, "Ariel"** (`zQzu7e27FKnjFswCra71`, Received
  Pronunciation). It works on the free plan.
  - The preset voices (Alice, Lily) were not her.
  - Alana (Voice Library), which Ariel picked from a description, needs the Creator tier.
  - Model: **`eleven_v4_turbo`** (Boris's choice).
- **Built 2026-12-20: speaking, then push-to-talk hearing** (Scribe runs in the cloud, so it doesn't
  need new hardware). Keyterms for the system's names: on the same recording, every name came out right
  and the word error rate went to 19.4 %.
- **Conversation mode, built 2026-12-20:** `scribe_v3_live` with `commit_strategy=turn_prediction`, so
  Scribe ends each turn.
  - The browser streams 16 kHz PCM directly to ElevenLabs with a **single-use token** from
    `/api/hear/live` (15-minute sessions, renewed automatically); the key stays on Uranus.
  - Echo: the browser's echo cancellation, plus a filter that ignores what matches her recent words.
  - Cost guard: it switches off after 3 minutes without a turn.
  - Protocol checked from Uranus with my recording (`bench/voice/live.py`): turns committed correctly,
    keyterms applied live.
- **Trade-off, accepted:** Boris's voice now goes to ElevenLabs. D3 preferred keeping voice at home;
  this hardware can't, and the local test confirmed it. Zero retention at ElevenLabs is enterprise-only.
  Revisit on new hardware.
- **Plan:** the free plan (10,000 characters a month) covers testing only. Daily voice use needs a paid
  plan. The cheapest is enough for a designed voice; only Library voices need Creator.

## D13 · Calendars: read-only through private iCal (ICS) addresses
**Decided 2026-12-23.**
- **One mechanism for every calendar:**
  - Google: *Settings → the calendar → Integrate calendar → Secret address in iCal format*.
  - Outlook.com and Microsoft 365: *Settings → Calendar → Shared calendars → Publish a calendar → ICS*.
  - A work calendar can be published as **free/busy only**, which is the D5 plan for the work account.
- **Why not OAuth for these:** no Google Cloud project or app registration, no browser sign-in to
  maintain on a headless Mac, and read-only by construction. Writing events, if ever needed, will need
  OAuth.
- **The work account can't publish outside the organisation, so it signs in instead** (added
  2026-12-23, `src/ariel/graph.py`):
  - Microsoft Graph, through an **app registration in the work tenant**, set up by its IT (me), with the
    delegated permission `Calendars.Read` only and public client flows allowed.
  - **Device code sign-in:** Uranus shows a code and I sign in with the work account in any browser. The
    app stays visible and revocable in Entra ID.
  - The refresh token, which Microsoft rotates on each use, is stored in `secrets.env` as
    `msgraph-<name>`.
  - **Modes:** `details` (titles and locations; private events always "(private)") or `busy-only`
    (only the times and the kind of busy, like a free/busy feed).
  - Free time and cancelled meetings are left out.
  - Whether work calendar content may go to a personal server and to Claude is a company-policy
    question, mine to decide as IT. `busy-only` is the conservative choice.
- **An ICS address is a credential** (whoever has it can read the calendar). It is stored in
  `secrets.env` as `calendar-<name>`, added with hidden input (`ariel calendar add NAME`), and never
  shown back.
- Feeds are fetched on demand and cached for 10 minutes. Recurring events are expanded with their
  exceptions; cancelled events are skipped. A broken feed is reported without hiding the others.
- **Ariel's view:**
  - Every new conversation starts with today and tomorrow.
  - The `calendar` tool reads any range of up to 62 days.
  - She plans around fixed events and never guesses what a "busy" block is.
- Live test on a made-up agenda: "Aide-moi à organiser demain" combined the events, a task due tomorrow
  and a project's next step. She noticed it was Christmas Eve (banks close early) and left travel time
  before the dentist.

## D7 · Other people at home
**Open.** Deferred. This has to be settled before any ambient listening (V3): multi-user handling,
consent, and never storing other people's speech.
