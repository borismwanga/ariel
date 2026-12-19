# Changelog / project log

Newest first.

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
