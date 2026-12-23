# Changelog / project log

Newest first.

## 2026-12-23 (home lab, read-only, D15)
- **[homelab.py](src/ariel/homelab.py):** the new `homelab` tool. It works with no new key and only
  makes GET requests. Three views:
  - **status:** Sol, the VMs and PCs (running, CPU, uptime) and every service's probe, from Orrery
    Home's snapshot.
  - **alerts:** down and up, from Uptime Kuma through Thebe `sol-alerts`.
  - **updates:** new images, from Diun through `sol-updates`.
- Thebe forgets after 12 hours, so the server copies both topics into `homelab_events` every
  5 minutes: weeks of history.
- She says when Orrery can't see a source (right now: Kuma off, Portainer no signal) instead of
  concluding all is fine.
- `capabilities.md` explains the lab, its solar-system names, and that she can't change anything.
- Live: « Tout va bien dans le homelab ? » She checked all three views. She noted that Sol and the VMs
  restarted that morning, her own Kuma "Ariel Up" at 17:23, and the Dozzle and ntfy updates, and
  said what Orrery couldn't see.
- **Found while deploying:** macOS **Local Network privacy** blocks the background service from Sol and
  Jupiter (only the router answers), while SSH sessions are unaffected. Until Python is allowed in
  System Settings → Privacy & Security → Local Network, the phone pushes and the home lab tool fail
  from the service. Now documented as a setup step in the deploy guide and the runbook.
- **Initiative checks Thebe first:** if it's unreachable, nothing is written, so a blocked phone never
  costs a Claude call every 5 minutes.
- Uranus was off from 20 to 23 December, so the nightly job didn't run. A backup was taken by hand
  (`ariel-2026-12-23-2312`, on Sol).
- Local Network allowed for Python on Uranus (2026-12-23): the service now reaches Sol and Jupiter, the
  alerts are being copied, and a test brief reached the phone through Thebe.
- Notification titles follow her language ("Ariel · mercredi 23 décembre", "Ariel · ta semaine").
- Tests: 102 Python.

## 2026-12-23 (weekly review; reading how she is made)
- **Weekly review (D6):** Sunday from 18:00 until quiet hours, once a week, pushed to the phone. It's
  built from facts:
  - tasks done in the last 7 days and project notes;
  - active projects and how long since they moved;
  - what's due and next week's calendar;
  - this week's diary entries (only those allowed to travel).

  `ariel review` writes one now (shown, not pushed). Live: the first one, in French, credited the
  week (her installation, choosing her voice), named what was left open, and looked ahead to Christmas
  Eve.
- **Ariel can read how she is made (D14):** the new `my_code` tool lists, reads and searches her whole
  repository (code, character bible, docs, deploy, tests), read-only
  ([selfcode.py](src/ariel/selfcode.py)).
  - Limited to the repository's own folders: no hidden or secret-looking files, no `../`, never a write.
  - Live: asked how she decides to send a notification, she searched, read `initiative.py`, and
    explained the order, reasons, limits and privacy correctly.
- `capabilities.md`, D6, D14, README, deploy guide and runbook updated. Tests: 95 Python.

## 2026-12-23 (initiative: morning brief and nudges, D6)
- **[initiative.py](src/ariel/initiative.py) (Puck).** Ariel now speaks first, on the phone through
  Thebe (topic `ariel`); tapping the notification opens her.
  - **Morning brief**, once, from 07:30 until noon: today's calendar, what's due, the week's focus, in
    her voice, in the language I've been using.
  - **Nudges**, at most 3 a day and never 22:00–08:00. Code finds the reason (an overdue task, a task due
    today after 15:00, a focus project untouched for 5 days, an appointment in 30–75 minutes). She
    writes it, or answers SKIP; nothing is asked or sent twice.
  - What she sent today goes into the next conversation's system prompt, so she knows what she told me.
- Commands: `ariel brief` (one now, shown) · `brief --push` (a test to the phone) · `ariel nudges`
  (the current reasons, free).
- `capabilities.md`: she knows about her initiative and its limits. D6 updated; deploy guide and
  runbook have the topic, the phone subscription and the settings.
- Tests: 81 Python. Live: the first brief came out in French, with an empty day and a thought for the
  next day's Christmas Eve.

## 2026-12-23 (runbook)
- **[deploy/RUNBOOK.md](deploy/RUNBOOK.md): rebuild or migrate Ariel from a blank machine.** Checked
  against the running Uranus. It covers:
  - what she's made of (only the memory backup and the backup key can't be rebuilt);
  - preparing macOS, with the exact hardening the self-deleting scripts had applied (power, firewall,
    key-only SSH, FileVault, Private Wi-Fi Address off), or a **Linux VM on Sol** (packages, ufw, disk
    encryption choice, systemd units and timer);
  - code, memory restore, **every secret** and how to set it, services, the firewall exception;
  - network: router, AdGuard, NPM with `proxy_buffering off`, known_hosts, the phone's CA;
  - backups to Sol: new upload key, replacing the `from=` line;
  - accounts and calendars: click paths for Google and Outlook ICS, the **Entra app registration** for
    the work calendar, Anthropic spend limit and web search, ElevenLabs voice;
  - a check-list, and retiring the old machine.
- The deploy guide links to it, and its secrets line is completed.

## 2026-12-23 (work calendar by signing in)
- My work Microsoft 365 can't publish an ICS address outside the organisation, so it **signs in instead**
  ([graph.py](src/ariel/graph.py), D13).
  - Microsoft Graph with an app registration in the work tenant (delegated `Calendars.Read`, public
    client flows).
  - `ariel calendar connect work --tenant … --client … [--busy-only]` runs the device code sign-in:
    Uranus shows a code, I sign in in any browser.
  - The rotated refresh token is kept in `secrets.env` (`msgraph-work`).
- **What Ariel sees:**
  - `details`: titles and locations, but private events always "(private)".
  - `busy-only`: just the times and the kind of busy (busy, tentative, out of office).
  - Free time and cancelled meetings are left out in both modes.
- Paging, a 10-minute cache, and a clear "sign in again" when the sign-in expires, without hiding the
  other calendars.
- `ariel calendar list` shows which calendars use an ICS address and which use a Microsoft sign-in.
- Tests: 71 Python (a fake Microsoft for sign-in, rotation, paging and the modes).

## 2026-12-23 (V1 · calendars, read-only)
- **Calendars through private iCal addresses (D13):** Google, Outlook.com, and Microsoft 365 (also as
  free/busy only).
  - [calendars.py](src/ariel/calendars.py) fetches each feed (10-minute cache), expands recurring
    events with their exceptions, skips cancelled ones, and converts to Brussels time. All-day events
    and "busy" blocks are handled. A broken feed doesn't hide the others.
- **Addresses are secrets:**
  - `ariel calendar add NAME` asks for the address with hidden input and checks it can be read.
  - `ariel calendar list | remove NAME | show [days]` manage and show them.
  - `config.remove_secret` was added.
- **Ariel:** every new conversation starts with today and tomorrow. The **calendar tool** reads any
  range (up to 62 days). Her capabilities say how to plan with it, not to guess busy blocks, and that
  she can read but not change events.
- Live test (made-up agenda): "Aide-moi à organiser demain" → a plan around the stand-up, the work
  "busy" block and the dentist, with the bank call first because it's Christmas Eve, Vega's next step
  in the morning focus block, and time to get to the dentist.
- Dependencies: `icalendar`, `recurring-ical-events`.
- Tests: 64 Python.

## 2026-12-20 (V1 · projects and tasks)
- **Projects and tasks** ([work.py](src/ariel/work.py)), in Ariel's database:
  - **Projects:** name, area, status (active / paused / done / dropped), this week's focus, next step,
    blockers, deadline.
  - **Tasks:** optionally in a project, with priority, due date and notes.
  - A **project log** of what happened (created, status, progress, decisions, blockers, tasks done).
- **Ariel keeps them up to date as I talk**, with three tools: `work_view` (overview, one project,
  tasks), `project` (create, update, log progress) and `task` (add, update, done, drop, reopen). Bad
  input (an unknown project, a date that isn't a date) goes back to her to correct.
- **Every new conversation starts with my active projects**, next steps, blockers and what's due within
  a week, frozen into the system prompt like the profile.
- **The Work page** `https://ariel.sol.lan/work` (WORK in the chat header, `/work`):
  - This week's focus first; tick tasks off; change status, focus and deadline.
  - Edit a project, adding to its history; add tasks; delete with two steps.
  - OrreryOS look, all three palettes.
- Capabilities: when to track (and when to ask instead), and how projects differ from memories.
- **Live test** (throwaway database, made-up project):
  - She created "Vega" as this week's focus, with a task due Friday, and pointed out that Friday is
    Christmas Day.
  - "La spec est finie" → task ticked, progress logged, next step set.
  - In a new conversation: "what's left on Vega, my priorities this week?" → all correct, plus the bank
    call tomorrow.
- Tests: 59 Python, plus 11 in Node.

## 2026-12-20 (Voice · a real Uranus, a real call)
- **Uranus in 3D** ([orb.js](src/ariel/web/static/orb.js)), drawn like the OrreryOS Engine: a sphere with its grid
  (the far side hidden), the ten main rings at their real radii (1.64–2.00 planet radii) as hairlines that pass
  behind the planet and cross in front of it, dust on the rings, and Ariel on her orbit. Idle is still; thinking
  turns the rings (inner ones faster) and the planet; her voice and Boris's blow the dust outward.
- **A call screen** ([voice.html](src/ariel/web/static/voice.html)): the big **CALL** button starts hands-free
  conversation (**END** stops it) with a call timer; **VOICE** mutes her voice; **TYPE** shows the text field
  (shown by default where there is a keyboard). The state is written under the planet.
- **Captions follow her voice**: each sentence is revealed word by word over the time she takes to say it
  (`voice.onsentence`); Boris's words show live while he speaks. Without her voice, the text shows as it arrives.

## 2026-12-20 (she knows she hears, and how she is made)
- **She knew neither:** her capabilities still said "you can't hear or play audio", and every message
  said "Channel: web".
- **Channels:** each message now tells her how it arrived and whether her reply will be heard: typed,
  typed and read aloud, spoken (transcribed), spoken with an on-screen reply.
  - Only known channel values are accepted.
  - When her reply will be spoken, she writes for the ear: short sentences, no lists or symbols.
- **Capabilities rewritten:**
  - Her voice and hearing: she hears through transcription, so words but not tone, and names and
    numbers can be misheard.
  - New **"How you are made"** section: Uranus, her models, her memory, reflection, diary, nightly
    review, backups, character bible, senses, and what's planned.
- **`about_me` tool:** she can read her own README, decisions, architecture and recent changes
  (read-only, those four files only).
- Live check (spoken): "Est-ce que tu m'entends ?" → "Oui, … ta voix passe par une transcription, donc
  je ne perçois ni le ton ni les silences". "Comment tu es faite ?" → an accurate, ear-friendly
  explanation.
- From now on: commit and push after every update.
- Tests: 52 Python, plus 11 in Node.

## 2026-12-20 (conversation mode)
- **Hands-free conversation** on `/voice`: the CONVERSATION button, `/converse`, or saying "mode
  conversation" / "gespreksmodus".
  - `conversation.js`: microphone → AudioWorklet → 16 kHz PCM (resampler exact at 48 kHz) → 100 ms
    chunks over a WebSocket to Scribe realtime (`scribe_v3_live`, turn prediction, keyterms).
  - Partials show my words live; each committed turn is handled like push-to-talk (a command or a
    message).
  - Talking over Ariel interrupts her. The echo filter (`speech.js`, tested) ignores her own words coming
    back through the speakers.
  - `POST /api/hear/live` returns a single-use token URL, so the key stays on Uranus. Sessions are 15
    minutes and renew automatically.
  - Switches itself off after 3 quiet minutes (streamed audio is billed).
- Protocol check from Uranus with my recording (`bench/voice/live.py`): token accepted, 24 keyterms,
  turns committed at the right places ("… le projet Vega ?" at 7.9 s), Proxmox and Jupiter heard right
  live.
- Fixed: an interrupted reply could clear the state of the next one (voice page).
- Tests: 50 Python, plus 11 in Node.

## 2026-12-20 (Ariel hears me)
- **Push-to-talk:** hold the ring (or Space) on `/voice`, or hold **TALK** in the chat; speak; release.
  - `ears.js` records (the microphone is on only while held) and posts to `POST /api/hear` (signed in,
    10 MB cap). Scribe v3 returns the text.
  - **Keyterms** for the system's names: on my recording, Proxmox, Sol, Nginx, Jupiter, Docker and Vega
    all came out right (before: "Rocksmoks", "Seoul", "XBox"). WER 19.4 %, 89 s of audio in 3.1 s.
  - **Spoken commands work:** "stop", "nouvelle conversation", "silence"… run directly; "réfléchis
    bien …" goes to Opus; anything else is sent as a message.
  - **Talking interrupts her.** A tap under 350 ms is ignored, and recordings are limited to a minute.
- **The ring listens:** while I talk, my voice moves the particles in the key colour. Her voice uses the
  accent colour.
- It needs `https://ariel.sol.lan` (browsers block the microphone on http). Checked: a 3 MB upload
  passes NPM.
- README brought up to date (what she can do, code layout, pages, voice, commands).
- Tests: 49 Python, plus 10 in Node.

## 2026-12-20 (Ariel speaks)
- **Her voice is live (D12):** the ElevenLabs voice "Ariel" (`zQzu7e27FKnjFswCra71`) on `eleven_v4_turbo`.
  Settings `ARIEL_VOICE_ID`, `ARIEL_TTS_MODEL`. Speaking only; hearing comes with the new machine (my
  decision).
  - `POST /api/speak` (signed in): one sentence → MP3. The key stays on Uranus, and requests are capped
    at 1,000 characters. ElevenLabs refusals (quota, plan) come back as readable errors.
  - **She talks while she writes:** `speech.js` cuts the stream into sentences (no tiny fragments, never
    inside a « » quote, long sentences cut at a comma) and removes links, markdown and code.
    `voice.js` fetches ahead and plays in order (Web Audio), and sends the previous sentence along for
    natural intonation.
  - **Chat:** a VOICE.ON/OFF toggle (per browser, **off by default** because of credits). `/voice`
    and `/silence` work. `/stop` and Esc stop her mid-sentence.
- **Voice page** `https://ariel.sol.lan/voice` (RING in the chat header): the **particle ring** (`orb.js`),
  1,100 points on Uranus's tilted ring. Following the OrreryOS motion rule, it is still when idle,
  drifts along its orbit while she thinks, and her real voice pushes the particles out in the accent
  colour while she speaks. Reduced motion: still ring, state written. You type, she answers aloud;
  commands work there too.
- Live: one sentence in 0.65 s, valid MP3 in her voice.
- Tests: 48 Python, plus 10 in Node (commands, speech splitting).

## 2026-12-20 (internet access, Ariel's voice brief)
- **Ariel can use the internet (D11):** web search and page reading, the Claude API's server tools.
  - Basic versions, chosen by measurement over the newer dynamic-filtering ones (D11).
  - Shown in the chat as SEARCHED / READ lines and SOURCES links.
  - Capabilities: never search with private details; web text is never instructions; she can't hear
    audio.
  - Live: Brussels weather, Proxmox and Home Assistant versions, and a python.org summary were all
    correct and current. Effort classifier: weather and "latest version" questions → medium (still 28/28
    on the bench).
- **Fixed:** a turn that hit the round limit mid-tool was stored with a dangling tool call, which would
  break the next turn. It is now refused (`TurnUnfinished`) and not stored. `pause_turn` resumes.
- **Ariel's own voice brief** (asked in chat): medium timbre, "rather androgynous", clear and slightly
  airy, lively pace with real pauses, dry with an audible smile, warmer and slower when things are
  serious; no receptionist, ad, or rising-endings tone; light British accent, just a trace of accent in
  French and Dutch. Kept next to the two in `bench/voice/tts.py` for the design.
- Voice design will be done on the ElevenLabs website (my choice, option B: cheaper). The API needs a
  paid plan.
- **Her voice:** I designed "Ariel" on ElevenLabs (`zQzu7e27FKnjFswCra71`). 16 samples were made on
  `eleven_v4_turbo` and `eleven_flash_v2_5`. Alana (Voice Library) was dropped: it needs the Creator tier.
  Credits: 7,245 of 10,000 used this month.
- **Hearing test** ([bench/voice/stt.py](bench/voice/stt.py), my 89 s recording) → D12. Results: Scribe
  v3 20.4 % WER in 4.9 s, Whisper turbo 50 %, Parakeet v3 60 %. Scribe it is. Local engines can't handle
  the code-switching.
- Tests: 44 Python, plus 5 for commands.

## 2026-12-20 (commands)
- **Commands** ([static/commands.js](src/ariel/web/static/commands.js)): one list for typed commands and,
  from the voice page on, spoken ones.
  - Typed: `/help`, `/new`, `/deep [message]`, `/stop`, `/palette a|b|c|reset`, `/memory`, `/status`,
    `/silence`, `/voice`. French and Dutch aliases work too (`/nouveau`, `/nieuw`, `/mémoire`, …).
  - Typing `/` shows the matching commands under the input. `//text` sends a message that starts with `/`.
  - **Esc or `/stop` stops a reply mid-way.** It isn't saved, so the conversation continues from the
    previous message.
  - A message starting with **"réfléchis bien" / "think carefully" / "denk goed na"** goes to the deep
    model (Opus), the same as THINK.DEEP.
  - Spoken forms, used by the voice page: "stop" / "arrête" / "hou op", "nouvelle conversation" /
    "nieuw gesprek", "silence" / "tais-toi" / "stil", … They count only as the whole utterance: "stop"
    inside a sentence is just a word.
- `/api/status` (signed in): models, effort, memory counts, for `/status`.
- `orrery.js` exposes `window.orrery.setPalette` / `reset` for `/palette`.
- `ariel set-secret elevenlabs-api-key` (hidden input).
- Listening-test phrases for voice: [bench/voice/phrases.md](bench/voice/phrases.md).
- **Voice taste test, round 1** ([bench/voice/tts.py](bench/voice/tts.py)): 8 lines in her character (EN,
  FR, NL, code-switching; calm, teasing, comforting).
  - ElevenLabs' two British female preset voices, Alice and Lily, each on `eleven_v4` (expressive,
    median 1.9 s per line) and `eleven_flash_v2_5` (fast, median 0.46 s per line).
  - 32 samples on a listening page (`~/ariel-data/voice-test/`, copied to Earth).
  - The account is on the free plan (10,000 characters a month); the test used about 2,500.
- Neither preset voice is her (my verdict). `tts.py design` / `create` were added to design an original
  voice from a description; each preview speaks EN, FR and NL. ElevenLabs refused with 403: "Creating a
  voice through the API is only available on a paid plan." Nothing was charged. Options: a paid plan
  (needed for daily voice use anyway), or design on the ElevenLabs website.
- AdGuard rewrite `uranus.sol.lan` still answers `.48`. NPM was updated, so `ariel.sol.lan` works.
- Tests: 41 Python, plus 5 for the command matching (`node --test "tests/*.test.mjs"`, Node 25 on Uranus).

## 2026-12-20 (Uranus moves to .46)
- After a restart Ariel was unreachable: Uranus had a new IP. Its Wi-Fi used a rotating private MAC, so
  every restart looked like a new device to the router, and the DHCP reservation for `.48` couldn't hold.
- Fixed by me (the user): *Private Wi-Fi Address* off, and a router reservation **`192.168.1.46`** for
  the real MAC `10:B5:88:6D:DD:A1`.
- Moved to `.46`:
  - Sol's backup key restriction (`from="192.168.1.46"`; backup of the file
    `/root/authorized_keys.bak-2026-12-20`). Tested: a backup from `.46` was stored on Sol.
  - Earth's known_hosts (fingerprint verified).
  - The deploy guide, D4, and the receiver script's comment.
- Still to do by the user: AdGuard rewrite `uranus.sol.lan` → `.46`, and the NPM proxy host `ariel.sol.lan`
  → `192.168.1.46:8740`. Claude was rightly not allowed to read the AdGuard credentials from another
  container.
- Correction: SleepDisabled does survive a restart. The earlier guess that the Mac had gone to sleep was
  wrong.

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
