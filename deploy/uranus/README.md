# Running Ariel on Uranus

| Item | Where |
|---|---|
| Code | `~/ariel` (for now synced from Earth with `tar`; a git clone once Uranus has GitHub access) |
| Python environment | `~/ariel/.venv`, built by `uv sync` (Python 3.12) |
| Data | `~/ariel-data/` (`ariel.db`, `logs/`, `taste/`), never in git |
| Secrets | `~/ariel-data/secrets.env`, mode 600, on the FileVault disk: `anthropic-api-key`, `login-hash`. Not the Keychain, which is locked in SSH sessions. |
| Service | LaunchAgent `lan.sol.ariel`, port 8740 |
| Address | `https://ariel.sol.lan` through Io (NPM on Jupiter) → `192.168.1.48:8740` |

## One-time setup

These steps need a real terminal (`ssh -t boris@192.168.1.48 "…"`) because they ask for input.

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
4. **Service:**
   ```
   mkdir -p ~/ariel-data/logs
   cp ~/ariel/deploy/uranus/lan.sol.ariel.plist ~/Library/LaunchAgents/
   launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/lan.sol.ariel.plist
   curl -s localhost:8740/health
   ```
5. **Proxy and DNS.**
   - **NPM (Io):** proxy host `ariel.sol.lan` → `http://192.168.1.48:8740`, with websockets on, the
     `*.sol.lan` certificate, and Force SSL.
   - **AdGuard (Europa):** no change needed, because the `*.sol.lan` wildcard already points at Io.
   - **NPM, Advanced tab:** add `proxy_buffering off;` so replies stream word by word.
6. **Monitoring:** add an HTTP monitor in Callisto (Uptime Kuma) on `http://192.168.1.48:8740/health`.

## Everyday commands

| Task | Command |
|---|---|
| Talk in the terminal | `cd ~/ariel && uv run ariel chat` (`--new` for a fresh conversation, `/deep …` for one Opus reply) |
| See her memory | `https://ariel.sol.lan/memory`, or `uv run ariel memory list` (`--past` includes what's no longer true) |
| Approval queue | `uv run ariel memory list --proposed` · `memory approve 12` · `memory reject 12` |
| Search / add / delete a memory | `uv run ariel memory search "…"` · `memory add "Boris …" --stability core` · `memory delete 12` |
| Calibrate effort and search | `uv run python bench/effort.py` (free) |
| Taste test (costs about $0.50) | `cd ~/ariel && uv run python bench/taste.py` |
| Restart after an update | `launchctl kickstart -k gui/$(id -u)/lan.sol.ariel` |
| Logs | `tail -f ~/ariel-data/logs/ariel.log` |
| Tests | `cd ~/ariel && uv run pytest -q` |
