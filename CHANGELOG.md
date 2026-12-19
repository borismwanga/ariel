# Changelog / project log

Newest first.

## 2026-12-19 (UI · OrreryOS palettes)
- The pages use OrreryOS's tokens for all three palettes (`static/orrery.css`) instead of a hand-copied palette A.
- **PAL** button: A / B / C per browser; server default `ARIEL_PALETTE`. Theme colour follows the palette.
- Host code in the headers from `ARIEL_HOST_CODE` (default `0xM13`, Uranus) instead of a hard-coded `0xL13`.
- Public `GET /api/ui` (host code, palette). PNG icons for the iPhone home screen and the web manifest.
- 40 tests.

## 2026-12-19 (M4 · Continuity)
- **Diary (episodes).** Once a conversation has been quiet for 30 minutes, Haiku writes a dated entry
  (an episodic memory with topics and sensitivity). Small talk leaves no entry, and a conversation that
  resumes gets an entry for the new part.
  - The running service checks every 5 minutes, and the nightly job catches up.
  - New conversations start with the last 3 entries ("Your last conversations").
  - New **`episodes` tool**: diary entries by date ("yesterday", "last week").
- **Nightly consolidation** ([memory/consolidation.py](src/ariel/memory/consolidation.py)): one Batch API
  request to Sonnet at half price.
  - Duplicates are merged automatically (the duplicate becomes history of the kept memory).
  - Contradictions and stale or unclear memories go to **TO.REVIEW** on the Memory page.
  - Every id is validated. Sealed memories and episodes are never sent.
- **Encrypted backups to Sol** (D10).
  - SQLite snapshot, integrity check, then `age` 1.4 (post-quantum key) to Boris's public key.
  - Uploaded through a forced-command SSH key to `/var/backups/ariel/` on Sol (keeps 30).
  - The private key is only on Earth.
  - **Misuse tests refused** (shell, unencrypted upload, port forwarding).
  - **Restore test passed** from Sol's copy: decrypted, integrity ok, identical counts to live.
- **Nightly job** `ariel nightly` (LaunchAgent `lan.sol.ariel.nightly`, 03:30): diary, backup,
  consolidation. Failures are pushed to the phone through Thebe (`sol-alerts`). Report in
  `~/ariel-data/nightly.json`.
- First full run on real data: 1 diary entry, backup stored on Sol, consolidation batch finished
  (nothing to merge or flag), no failures. A repeated date in diary entries was fixed in the prompt.
- CLI: `ariel episodes`, `ariel backup`, `ariel nightly`. Inspector: TO.REVIEW section, DIARY source.
- Sol repo updated (receiver script, key, docs).
- 37 tests.

## 2026-12-19 (M3 · Learning)
- **Reflection** ([memory/reflection.py](src/ariel/memory/reflection.py)).
  - After each exchange (skipped for trivial messages), Haiku 5.5 reads the exchange together with
    related memories, including proposed and rejected ones.
  - It returns create / supersede / confirm operations as structured JSON, each with Boris's exact
    words as evidence.
  - It runs in the background and never delays the reply.
- **Policy, in code, not the model:**
  - Explicit and confident → active.
  - A safe, confident inference (normal sensitivity, confidence ≥ 0.85) → active.
  - Private, personal inferences, or uncertain → **proposed** (approval queue).
  - Confidence < 0.5 → ignored.
  - Rejected memories are never proposed again.
- **Memory lifecycle:** approve (a proposed replacement supersedes on approval), reject, confirm, edit
  (corrections in place, re-embedded, fields logged). Each memory keeps its evidence.
- **Memory inspector** at `https://ariel.sol.lan/memory`:
  - The approval queue.
  - All memories, with search in any language and active / past / rejected filters.
  - Edit, delete (two-step), source (Boris's words plus the exchange it came from), add by hand.
  - A Learned feed of recent activity.
  - The chat header shows **MEMORY · n** when something awaits approval.
- **CLI:** `ariel memory list --proposed`, `memory approve ID`, `memory reject ID`.
- **Character:** no guessing Boris's gender ("tonton Boris" in the live test). French and Dutch are
  phrased around it.
- **Live tests** (throwaway database):
  - Reflection stored "sister in Ghent, baby Lina" by itself, skipped back pain and small talk.
  - "Note pour plus tard : allergique aux noix" → stored `private` by Ariel's own tool. Reflection
    didn't duplicate it.
- 29 tests. **Live on Uranus.** The existing memories migrated cleanly (new columns `replaces`,
  `evidence`).
- **Fixed `.gitignore`:** the unanchored `memory/` (meant for personal data) also matched the code in
  `src/ariel/memory/`. The M1 and M2 commits are missing that whole package: the store, memories,
  embeddings and reflection. The patterns are now anchored (`/memory/`, `/data/`, `/models/`), and this
  commit adds the package. Uranus always ran the complete code (synced by `tar`, not git).

## 2026-12-19 (M2 · Recall)
- **Memory (Miranda).**
  - `memories` table: kind, stability, sensitivity, tags, source, validity dates, supersession.
  - FTS5 keyword index and `sqlite-vec` vector index (local `embeddinggemma`), merged by reciprocal rank
    fusion.
  - Audit log. A delete is real, and the log keeps only that a deletion happened.
- **Read path.**
  - The profile (core facts plus behaviour rules) goes in the system prompt, frozen per conversation.
  - Relevant memories are recalled automatically into each turn's note, at most once per conversation.
  - **`recall` tool** for deliberate searches, including memories that are no longer true.
- **Teach by talking: `remember` tool.** Ariel stores what she's told, and a change replaces the old
  memory (old one kept as history). Sealed memories never travel; private ones only when relevant.
- **Automatic effort (D9).** A local classifier picks low / medium / high per message: 28/28 on unseen
  messages. Effort changes are per-message system messages, so the cache stays warm.
- **History safety.** Each conversation keeps the system prompt it started with, and requests use
  `block_binding: drop_block`, so editing the character file never breaks a running conversation.
- **Character:** new "Directness" section (frank about anything, no lecturing, a plain "I won't, here's
  why"). Capabilities rewritten for M2. Memories name Boris and use no pronouns.
- **Calibrated on real embeddings:** automatic recall cutoff 0.60, `recall` tool 0.68 (cosine distance).
- **Web:** shows REMEMBERED / RECALLED lines and the effort level on each reply. **CLI:**
  `ariel memory add | list | search | delete | reindex`.
- **End-to-end test against the API** (throwaway database): remembered a project told in French, knew
  it in a new conversation, replaced it on "moved to Vega", and answered "what before Vega?" in Dutch
  from history.
- Ollama: deleted `gemma3:4b` and `qwen3.5:4b`; only `embeddinggemma` stays.
- 21 tests. **Live on Uranus** with an empty memory.

## 2026-12-19 (M1 · model decided)
- **Local taste test** ([bench/taste_local.py](bench/taste_local.py)) on Uranus:
  - `gemma3:4b`: invented a shared past and copied example lines.
  - `qwen3.5:4b`: 10.8 s median, wrong languages, sometimes harsh, 4.3 GB of RAM.

  Neither can be Ariel on 8 GB. Local conversation waits for the hardware upgrade.
- **D8: Sonnet 5.5 is Ariel's conversation model** (chosen by me, on cost). Opus 5.5 stays available
  through THINK.DEEP.

## 2026-12-19 (M1 · first words, taste test 1)
- API key and login password stored. Smoke test: two turns, English then French. She was honest that
  she knows nothing yet, and the second turn read 2,309 tokens from cache.
- **Taste test 1** (8 scenarios, effort `low`; report in `~/ariel-data/taste/` on Uranus).
  - Cost: Haiku $0.002, Sonnet $0.034, Opus $0.071.
  - **Opus** holds the character best: timing, restraint ("I've said my bit and I won't repeat it"),
    and the smartest planning.
  - **Sonnet** is good but more assistant-like: it footnoted a joke with a memory disclaimer, re-asked a
    skipped question, and made one French slip.
  - **Haiku** copied example lines from the bible, answered English in French, and invented "you asked
    for my real opinion".
  - New recommendation: Opus for conversation, Haiku for reflection, Sonnet for the nightly pass.
    Waiting for the user's decision.
- Character bible: three fixes from the test (let skipped questions go, no disclaimers that break a
  joke, never reuse example wording).
- **Ariel runs as a service on Uranus** (LaunchAgent `lan.sol.ariel`, `/health` OK on the Mac itself).
  The firewall step is corrected: the process is Homebrew's inner `Python.app`.
- **Ariel is reachable:** `http://192.168.1.48:8740` and `https://ariel.sol.lan` (NPM proxy host added
  by the user). Gotcha: after the firewall exception was added, Ariel stayed blocked until the service
  was restarted, because the exception only covers newly opened sockets. Added to the deploy guide.

## 2026-12-19 (M1 · Voice)
- **Character bible** [persona/ariel.md](persona/ariel.md), first draft. Open question in it: does she
  ever call me "Peter"? [persona/capabilities.md](persona/capabilities.md): what she can do in M1 (talk
  only, no memory between conversations), so she never claims abilities she doesn't have.
- **Service** (Python 3.12, uv):
  - The conversation loop with a frozen, cached system prompt. A per-turn system note gives the local
    time and the channel.
  - Streaming Claude calls with adaptive thinking and refusal fallback.
  - Conversations stored append-only in SQLite, thinking blocks included. A turn is stored only once it
    is complete, so failed or refused turns leave no trace.
- **Models:** default Sonnet 5.5 at `low` effort. **THINK.DEEP** sends one turn to Opus 5.5 at `medium`.
  Both are settings (`ARIEL_CHAT_MODEL`, …) until the taste test decides.
- **Web app:**
  - Chat UI in OrreryOS style (palette A, bundled JetBrains Mono, `// ARIEL.0xL13 — M1`), installable
    as a PWA.
  - Password login (scrypt hash in the Keychain), streaming replies.
  - `/health` for Uptime Kuma.
- **CLI:** `ariel serve`, `ariel chat` (terminal; `/deep` for one Opus reply), `ariel set-password`.
- **Taste test** [bench/taste.py](bench/taste.py): 8 scenarios on Haiku, Sonnet and Opus, written side by
  side with the cost of each.
- **Tests:** 9 passing on Uranus (`uv run pytest`). Checked that the installed SDK (anthropic 2.23)
  accepts every request parameter.
- **Secrets moved from the Keychain to `~/ariel-data/secrets.env`** (mode 600). The login Keychain
  refuses writes in SSH sessions ("User interaction is not allowed", exit 36). New command
  `ariel set-key` reads the API key with hidden input.
- **Deploy:** [deploy/uranus](deploy/uranus/README.md) (LaunchAgent `lan.sol.ariel`, port 8740). Code
  is at `~/ariel` on Uranus. Waiting for the API key, the login password, the firewall exception and
  the NPM proxy host.

## 2026-12-19 (models)
- Architecture and Python agreed.
- Model tiers added to [architecture §5](docs/architecture.md#5-reasoning-oberon-and-cost):
  Premium, Balanced and Budget. The recommendation is **Balanced**:
  - Sonnet 5.5 for conversation, with Opus 5.5 on demand
  - Haiku 5.5 for reflection
  - Sonnet 5.5 (Batch) for the nightly pass
  - about $10–27 / month

  Not chosen yet; M1 includes a taste test across models.
- Ollama on Uranus:
  - Deleted `gemma4` (both tags), `qwen3:4b` and `qwen3.5:4b`.
  - Benchmarked `bge-m3`, `qwen3-embedding:0.6b` and `embeddinggemma` on cross-lingual retrieval.
    **`embeddinggemma` kept** (24/24, 27 ms, 0.69 GB); the other two deleted.
  - 112 GB now free.
- Benchmark saved as [bench/embeddings.py](bench/embeddings.py).
- README: removed the UTF-16 `# ariel` line (the file is UTF-8 again) and added the architecture link.
- D4: documented the FileVault restart trade-off, and that Ollama needs its own launchd service.

## 2026-12-19 (V0 architecture)
- [architecture.md](docs/architecture.md): V0 proposal.
  - One Python service on Uranus.
  - SQLite memory with full-text and vector search, and local embeddings (Ollama).
  - Claude Opus 5.5 for reasoning.
  - A web app (PWA) at `ariel.sol.lan`.
  - Build order M1–M5.
- D3: corrected the retention wording. The API doesn't train on data, but zero retention isn't
  available to a personal account.
- Uranus: FileVault is on. Homebrew has `uv`, Python 3.12/3.14, SQLite and Node. Ollama 0.40.22 holds
  about 15 GB of models (`qwen3:4b`, `qwen3.5:4b`, `gemma4`).
- Earth: `uranus.sol.lan` added to known_hosts (same host key as `192.168.1.48`).

## 2026-12-19 (Uranus hardening)
- `uranus-setup-1.sh` ran: Citrix is fully removed (verified), and the Mac is renamed **Uranus** / `uranus`.
- AdGuard rewrite `uranus.sol.lan` → `192.168.1.48` (added by the user).
- `authorized_keys`: removed a broken duplicate of Earth's key (backup kept).
- `uranus-setup-2.sh` ran: sleep disabled (including with the lid closed), firewall on, SSH keys only
  (a password login is refused with `Permission denied (publickey)`) ([D4](docs/decisions.md#hardening)).
  `autorestart` is not supported on MacBooks.

## 2026-12-19 (Uranus clean base)
- Removed from the Mac: OpenClaw (with its data and credentials), Open WebUI, Brave (with all its data)
  and the user part of Citrix. Details are in [D4](docs/decisions.md#clean-base-2026-12-19).
- Written `~/uranus-setup-1.sh` (needs `sudo`): removes Citrix's system part and renames the Mac to
  `uranus`.
- Corrected: Homebrew *is* installed (`/opt/homebrew`). The first survey missed it because it isn't on
  the SSH PATH.
- To do: revoke OpenClaw's Telegram bot token and Anthropic credentials.

## 2026-12-19 (later)
- D3 **decided:** hybrid reasoning from day one, under "data stays home, thoughts can travel".
- D4: the MacBook's IP is **192.168.1.48**, and SSH works with a key. The read-only survey found:
  - a macOS 27 beta
  - `sleep 1` on AC
  - the firewall off
  - default sshd, so passwords are accepted
  - existing Ollama, Open WebUI and a running `openclaw-gateway`

  Nothing was changed on the Mac.
- D5: rejected visual (screen) access to the work account. Proposed instead: free/busy calendar, what I
  share myself, a `work` memory tag, and asking IT.

## 2026-12-19
- **Ariel is named.** The assistant is Ariel, a moon of **Uranus**, the new AI host planet in the Sol
  system ([naming](docs/naming.md)).
- Repo created: vision, product specification, decision log and naming.
- Decided:
  - English is the default language, and she mirrors mine.
  - Her persona is a native British woman fluent in French and Dutch.
  - The V0 host is the MacBook Air M1 8 GB, named Uranus.
  - Integrations in scope: Google, Microsoft 365, Earth, iPhone, iPad, Sol.
  - Initiative uses both briefs and nudges.
- Proposed: hybrid reasoning from day one, under "data stays home, thoughts can travel" ([D3](docs/decisions.md)).
- Open: the MacBook's IP. The address given (`192.168.1.4`) belongs to Earth (resolved later the same day).
