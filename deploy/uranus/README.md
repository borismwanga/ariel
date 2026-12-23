# Running Ariel on Uranus

> Rebuilding or moving Ariel to another machine (e.g. a VM on Sol): follow [../RUNBOOK.md](../RUNBOOK.md).
> It covers everything from a blank machine, including what lives outside the repo.

| Item | Where |
|---|---|
| Code | `~/ariel` (for now synced from Earth with `tar`; a git clone once Uranus has GitHub access) |
| Python environment | `~/ariel/.venv`, built by `uv sync` (Python 3.12) |
| Data | `~/ariel-data/` (`ariel.db`, `logs/`, `taste/`, `backups/`, `nightly.json`), never in git |
| Secrets | `~/ariel-data/secrets.env`, mode 600, on the FileVault disk: `anthropic-api-key`, `login-hash`, `elevenlabs-api-key`, `backup-recipient`, `calendar-<name>`, `msgraph-<name>` (the full table is in [RUNBOOK.md §5](../RUNBOOK.md#5-secrets)). Not the Keychain, which is locked in SSH sessions. |
| Service | LaunchAgent `lan.sol.ariel`, port 8740 |
| Address | `https://ariel.sol.lan` through Io (NPM on Jupiter) → `192.168.1.46:8740` |

## One-time setup

These steps need a real terminal (`ssh -t boris@192.168.1.46 "…"`) because they ask for input.

1. **API key.** In the Claude Console, create a key named `ariel-uranus`. While there, set a monthly spend
   limit on its workspace: that is the hard budget cap. Then store it. The command prompts with hidden
   input, so the key never appears on screen or in the shell history:
   ```
   cd ~/ariel && /opt/homebrew/bin/uv run ariel set-key
   ```
2. **Web login password:**
   ```
   cd ~/ariel && /opt/homebrew/bin/uv run ariel set-password
   ```
3. **Firewall.** The Python that runs Ariel isn't signed, so the firewall blocks it until it's added.
   Homebrew's Python re-launches itself as an inner `Python.app`, and that inner app is what the
   firewall sees:
   ```
   PY="$(dirname "$(readlink -f ~/ariel/.venv/bin/python)")/../Resources/Python.app"
   sudo /usr/libexec/ApplicationFirewall/socketfilterfw --add "$PY"
   sudo /usr/libexec/ApplicationFirewall/socketfilterfw --unblockapp "$PY"
   ```
   Then **restart Ariel** (`launchctl kickstart -k gui/$(id -u)/lan.sol.ariel`). The exception only
   applies to sockets opened after it was added, so a running Ariel stays blocked until restarted.

   The path contains the Python version (`Cellar/python@3.12/3.12.14`). **Redo this step after Homebrew
   upgrades Python**, or Ariel goes unreachable from other machines while still answering on the Mac
   itself.

   **Local Network permission** (macOS 15 and later). The service runs in the background, and macOS
   blocks background apps from the LAN until they're allowed: the router answers, but Sol and Jupiter
   give "No route to host" (`OSError 65`). Commands run over SSH aren't affected, which hides the
   problem. Without it, the phone pushes (Thebe) and the home lab tool fail; the backup still works,
   because Apple's own `ssh` is exempt.
   - On the Mac's screen (Parsec or in person): **System Settings → Privacy & Security → Local
     Network**, turn on **Python** (or `python3.12`). If it isn't listed, restart Ariel and look for
     the "would like to find and connect to devices on your local network" prompt on screen; allow it.
   - Restart Ariel, then check `grep -i "unreachable\|No route" ~/ariel-data/logs/ariel.log` stays
     quiet.
   - Like the firewall exception, **check it again after Homebrew upgrades Python**.
4. **Service:**
   ```
   mkdir -p ~/ariel-data/logs
   cp ~/ariel/deploy/uranus/lan.sol.ariel.plist ~/Library/LaunchAgents/
   launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/lan.sol.ariel.plist
   curl -s localhost:8740/health
   ```
5. **Proxy and DNS.**
   - **NPM (Io):** proxy host `ariel.sol.lan` → `http://192.168.1.46:8740`, with websockets on, the
     `*.sol.lan` certificate, and Force SSL.
   - **AdGuard (Europa):** no change needed, because the `*.sol.lan` wildcard already points at Io.
   - **NPM, Advanced tab:** add `proxy_buffering off;` so replies stream word by word.
6. **Monitoring:** add an HTTP monitor in Callisto (Uptime Kuma) on `http://192.168.1.46:8740/health`.

## Nightly job and backups (M4)

LaunchAgent `lan.sol.ariel.nightly` runs `ariel nightly` at **03:30**:

1. **Diary entries** for conversations that have been quiet for 30 minutes. The running service also
   does this every 5 minutes; this run is a catch-up.
2. **Encrypted backup to Sol:**
   - A consistent SQLite snapshot is taken and integrity-checked.
   - It's encrypted with `age` (1.4, post-quantum key) to the public key in `secrets.env`
     (`backup-recipient`).
   - It's piped over SSH with `~/.ssh/ariel_backup` to Sol's receiver, which stores it in
     `/var/backups/ariel/` and keeps the last 30.
   - The unencrypted snapshot is deleted at once. The last 3 encrypted copies also stay in
     `~/ariel-data/backups/`.
3. **Consolidation** (Batch API, Sonnet): merges duplicates and flags contradictions and stale memories
   for TO.REVIEW. If the batch isn't finished within 2 hours, the next night collects it.

**Report:** `~/ariel-data/nightly.json` (last run) and `~/ariel-data/logs/nightly.log`. **Any failure is
pushed to the phone** through Thebe (`sol-alerts`).

### The backup key

| Key | Where | What it does |
|---|---|---|
| age **public** key | `~/ariel-data/secrets.env` on Uranus | encrypts; useless for decrypting |
| age **private** key | `C:\Users\boris\.ariel\backup-identity.txt` on **Earth only**. **Also keep a copy in a password manager.** | the only way to read a backup. If it's lost, every backup is lost. |
| SSH upload key | `~/.ssh/ariel_backup` on Uranus | can only hand one file to Sol's receiver |

### Restore

Tested 2026-12-19: the copy on Sol decrypted, passed the integrity check, and matched the live
database. Needs `age` 1.4 or later wherever you decrypt.

```
# 1. stop Ariel (on Uranus)
launchctl bootout gui/$(id -u)/lan.sol.ariel
# 2. fetch the backup you want from Sol to Uranus (from Earth)
ssh root@192.168.1.45 'ls -1t /var/backups/ariel/'
ssh root@192.168.1.45 'cat /var/backups/ariel/<file>' | ssh boris@192.168.1.46 'cat > /tmp/restore.db.age'
# 3. decrypt with the key streamed from Earth (it never touches Uranus's disk)
cat C:\Users\boris\.ariel\backup-identity.txt | ssh boris@192.168.1.46 "/opt/homebrew/bin/age -d -i /dev/stdin -o /tmp/restore.db /tmp/restore.db.age"
# 4. on Uranus: check it, keep the current database aside, put the restored one in place
sqlite3 /tmp/restore.db 'PRAGMA integrity_check'
mv ~/ariel-data/ariel.db ~/ariel-data/ariel.db.before-restore
rm -f ~/ariel-data/ariel.db-wal ~/ariel-data/ariel.db-shm
mv /tmp/restore.db ~/ariel-data/ariel.db && rm /tmp/restore.db.age
# 5. start Ariel again
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/lan.sol.ariel.plist
```

## Everyday commands

| Task | Command |
|---|---|
| Talk in the terminal | `cd ~/ariel && uv run ariel chat` (`--new` for a fresh conversation, `/deep …` for one Opus reply) |
| See her memory | `https://ariel.sol.lan/memory`, or `uv run ariel memory list` (`--past` includes what's no longer true) |
| Approval queue | `uv run ariel memory list --proposed` · `memory approve 12` · `memory reject 12` |
| Search / add / delete a memory | `uv run ariel memory search "…"` · `memory add "Boris …" --stability core` · `memory delete 12` |
| Calibrate effort and search | `uv run python bench/effort.py` (free) |
| Connect a calendar | `uv run ariel calendar add personal` (asks for the private ICS address, hidden) · `calendar list` · `calendar show 7` · `calendar remove NAME` |
| Connect the work calendar (Microsoft 365, signing in) | `uv run ariel calendar connect work --tenant TENANT_ID --client CLIENT_ID [--busy-only]`: open the link shown, enter the code, sign in with the work account. Needs the app registration (D13). |
| Morning brief, weekly review and nudges (D6) | run inside the service every 5 minutes. `uv run ariel brief` writes one now (shown, not pushed) · `brief --push` sends a test to the phone · `uv run ariel review` writes this week's review (shown, not pushed) · `uv run ariel nudges` lists what could be worth a nudge now (free). On the phone: subscribe to the topic **`ariel`** on Thebe. |
| Home lab (D15) | nothing to set up. She reads Orrery Home (`http://192.168.1.41:3012/api/snapshot`) and Thebe's `sol-alerts` / `sol-updates`, and copies the alerts into her database every 5 minutes. Check: `curl -s http://192.168.1.41:3012/api/snapshot \| head -c 200` from Uranus. |
| Diary entries now | `uv run ariel episodes` (`--quiet 0` includes conversations still going) |
| Backup now | `uv run ariel backup` |
| Whole nightly job now | `uv run ariel nightly`, or `launchctl kickstart gui/$(id -u)/lan.sol.ariel.nightly` |
| Taste test (costs about $0.50) | `cd ~/ariel && uv run python bench/taste.py` |
| Restart after an update | `launchctl kickstart -k gui/$(id -u)/lan.sol.ariel` |
| Logs | `tail -f ~/ariel-data/logs/ariel.log` |
| Tests | `cd ~/ariel && uv run pytest -q` |
