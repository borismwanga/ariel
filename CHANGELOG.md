# Changelog / project log

Newest first.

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
