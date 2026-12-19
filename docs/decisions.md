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
**Proposed 2026-12-19.** The rule is: **data stays home, thoughts can travel.**

The tension: all personal data must stay local, but local models are not accurate enough for the
reasoning and personality we want. On an M1 with 8 GB, the largest model that fits next to everything
else is small (about 3–4B parameters, quantized). That size is good for helpers and not good enough to be
Ariel's mind.

Proposed design:
1. **Everything stored is local.** Memory, documents, the indexes over them, integration tokens and
   conversation history all stay on Uranus. Nothing is synced to any cloud.
2. **The cloud model is stateless.** For each turn, a local gatekeeper (Oberon) builds the *minimum*
   context that turn needs and sends it. The provider never receives the full memory, and the API is used
   without data retention.
3. **Sensitivity tags decide what can travel.** Each memory has a sensitivity level, and I decide which
   levels may leave the house (for example, *health* never does). When a topic can't travel, Ariel thinks
   locally and says so.
4. **Local models do the housekeeping:** embeddings, search, language detection, routing, and the first
   pass at classifying memories.
5. **Switching to local later is a configuration change.** When the hardware allows it (for example, a
   GPU on Sol), Oberon routes more to local models without changing anything else.

This changes your original order, "local first, hybrid later". On this hardware, a purely local V0 would
make Ariel feel like a weaker product than she is. I recommend hybrid reasoning from day one, with the
data rules above.

**Open:** which cloud provider and model, the default travel rules per sensitivity level, and a monthly
budget.

## D4 · V0 host: MacBook Air M1 8 GB = Uranus
**Decided 2026-12-19.**
- The MacBook is dedicated to Ariel and takes the name **Uranus** (hostname `uranus`, DNS `uranus.sol.lan`).
- **Open:** its IP address. `192.168.1.4` was given, but that is **Earth** (router reservation, see Sol's
  changelog 2026-12-12). It needs its own router reservation and an AdGuard rewrite.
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

**Watch out: the work Microsoft 365 account.** Your employer's tenant may block third-party app
registrations, or may require admin consent for them. Work data on a personal AI system may also break
company policy. Check before connecting it. Until then, work context can come from what you tell Ariel
directly.

## D6 · Initiative: both briefs and nudges
**Decided 2026-12-19.** Ariel uses scheduled moments (a morning brief and a weekly review) *and*
occasional spontaneous nudges.

Proposed defaults, to tune with use:
- At most 3 unsolicited nudges per day, and no nudges during quiet hours (22:00–08:00).
- Each nudge must say *why now*.
- Phone notifications go through **Thebe** (ntfy), which already exists on Jupiter.

## D7 · Other people at home
**Open.** Deferred. This has to be settled before any ambient listening (V3): multi-user handling,
consent, and never storing other people's speech.
