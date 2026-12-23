# Rebuild or migrate Ariel

One document to bring Ariel up on a new machine, or to move her to the next one (most likely a VM on Sol),
without losing anything. Follow it top to bottom. Day-to-day commands are in
[uranus/README.md](uranus/README.md); the reasons behind each choice are in
[../docs/decisions.md](../docs/decisions.md).

Last checked against the running Uranus: 2026-12-23 (macOS 27.0, Python 3.12.14, uv 0.11.6, age 1.4.0,
Ollama 0.40.25).

## 0. What Ariel is made of

| Part | Where it lives | Comes back from |
|---|---|---|
| Code, character, docs | GitHub `borismwanga/ariel` | `git clone`. Ariel reads this copy of herself (`my_code`, D14), so the repository must sit at `~/ariel` next to the running code. |
| **Her memory**: conversations, memories, diary, projects, tasks | `~/ariel-data/ariel.db` (one SQLite file) | **the nightly backup on Sol** (step 4) |
| **Secrets** | `~/ariel-data/secrets.env` (mode 600; never backed up, never in git) | re-entered by hand (step 5) |
| Backup decryption key | **Earth** `C:\Users\boris\.ariel\backup-identity.txt` + password manager | you |
| Local model | Ollama `embeddinggemma` (memory search, effort classifier) | `ollama pull` |
| Services | LaunchAgents `lan.sol.ariel`, `lan.sol.ariel.nightly` (macOS) or systemd units (Linux) | step 6 |
| Outside the machine | router reservation, AdGuard, NPM, Sol's backup key, Uptime Kuma, Anthropic, ElevenLabs, calendars | steps 7–9 |

Rebuildable: everything except **the memory** (backup) and **the backup key** (yours). Keep both safe.

## 1. Before you start (when migrating)

1. On the old machine, take a fresh backup and check it reached Sol:
   ```
   cd ~/ariel && uv run ariel backup          # prints "stored ariel-….db.age" from Sol
   ```
2. Stop the old Ariel so no new memories are written after that backup:
   ```
   launchctl bootout gui/$(id -u)/lan.sol.ariel; launchctl bootout gui/$(id -u)/lan.sol.ariel.nightly
   ```
3. Have the backup private key at hand (Earth, or the password manager).
4. Note the old secrets you'll need to re-enter (step 5). The calendar addresses can be copied again
   from Google and Outlook; nothing else needs the old values.

## 2. Prepare the machine

### macOS (as on Uranus)

```
# Homebrew (https://brew.sh), then:
brew install uv age python@3.12 sqlite
brew install --cask ollama          # or the app from ollama.com; it runs `ollama serve` at login
ollama pull embeddinggemma
# optional: node (JavaScript tests), ffmpeg (bench/voice)
brew install node ffmpeg
```

**Hardening**: these are the settings Uranus runs with (the one-off setup scripts deleted themselves).

1. **No sleep**, also with the lid closed; wake on LAN:
   ```
   sudo pmset -c sleep 0 disksleep 0 powernap 0 womp 1 displaysleep 5
   sudo pmset -a disablesleep 1
   ```
   `autorestart` isn't supported on MacBooks. The battery covers short power cuts.
2. **Firewall on**, with signed apps allowed (sshd, Tailscale, Parsec):
   ```
   F=/usr/libexec/ApplicationFirewall/socketfilterfw
   sudo $F --setglobalstate on; sudo $F --setallowsigned on; sudo $F --setallowsignedapp on; sudo $F --setstealthmode off
   ```
   The exception for Ariel's own Python comes in step 6, after it exists.
3. **SSH with keys only:** turn on Remote Login (System Settings → General → Sharing), put Earth's
   public key in `~/.ssh/authorized_keys`, then create `/etc/ssh/sshd_config.d/000-uranus.conf`:
   ```
   # Key-only SSH. Read before macOS's 100-macos.conf; in sshd the first value wins.
   PasswordAuthentication no
   KbdInteractiveAuthentication no
   PermitRootLogin no
   ```
   Check with `sudo sshd -t`, then confirm from Earth that a password login is refused.
4. **FileVault on.** After any restart the Mac waits at the unlock screen until someone types the
   password on the Mac itself. For planned restarts, use `sudo fdesetup authrestart` (D4).
5. **Wi-Fi:** System Settings → Wi-Fi → Details → **Private Wi-Fi Address: Off**. With a rotating
   address, the router sees a new device on every restart and the reservation can't hold.
6. **Rename** the machine (Sol naming: the AI host is **Uranus**):
   `sudo scutil --set ComputerName Uranus; sudo scutil --set LocalHostName uranus; sudo scutil --set HostName uranus`.

### Linux VM on Sol (the planned migration)

The name stays **Uranus** (D4). Only the hardware changes. Create the VM in Proxmox (e.g. VM 102, Debian 13,
2–4 vCPU, 4–8 GB RAM, 32 GB disk; more RAM if local models come later), then:

```
sudo apt install -y git sqlite3 age curl
curl -LsSf https://astral.sh/uv/install.sh | sh              # uv
curl -fsSL https://ollama.com/install.sh | sh                 # Ollama, as a systemd service
ollama pull embeddinggemma
```

- **SSH:** keys only (`PasswordAuthentication no` in `/etc/ssh/sshd_config.d/`).
- **Firewall:** `ufw allow from 192.168.1.0/24 to any port 8740` plus SSH. No per-app exception, unlike
  macOS.
- **Disk:** there's no FileVault. Either encrypt the VM disk (LUKS) or accept that Sol's disk holds the
  memory unencrypted, and record the choice in D4.
- **Host code:** set `ARIEL_HOST_CODE=0xV102` (a VM uses its Proxmox VMID in OrreryOS headers).
- **Paths:** the same layout under the service user's home: `~/ariel`, `~/ariel-data`.
- **Not needed on Linux:** the macOS firewall dance, `pmset`, the inner `Python.app`.

## 3. Get the code

```
git clone https://github.com/borismwanga/ariel ~/ariel        # or a deploy key if the repo is private
cd ~/ariel && uv sync --python 3.12
uv run pytest -q                                              # everything green before going further
```

## 4. Bring the memory back

Skip this for a fresh Ariel. Otherwise follow **Restore** in [uranus/README.md](uranus/README.md#restore).
In short:

1. Fetch the newest `ariel-….db.age` from Sol's `/var/backups/ariel/`.
2. Decrypt it with the private key **streamed** from Earth, so it never sits on the new disk.
3. Run `PRAGMA integrity_check`.
4. Put the file at `~/ariel-data/ariel.db`.

Tables are added or migrated automatically on start, so an older backup works with newer code.

## 5. Secrets

All live in `~/ariel-data/secrets.env` (mode 600). Enter each in a real terminal (`ssh -t …`); input is
hidden.

| Name | What | How |
|---|---|---|
| `anthropic-api-key` | her mind (Claude). Create the key in the Claude Console and **set a monthly spend limit** there | `uv run ariel set-key` |
| `login-hash` | the web login password, stored as a hash | `uv run ariel set-password` |
| `elevenlabs-api-key` | her voice and her hearing | `uv run ariel set-secret elevenlabs-api-key` |
| `backup-recipient` | the **public** age key for encrypting backups. Use the same key as before, or backups get a new key | `age-keygen -y backup-identity.txt` gives it, then `uv run python -c "from ariel.config import write_secret; write_secret('backup-recipient', '<age1…>')"` |
| `calendar-<name>` | a calendar's private ICS address | `uv run ariel calendar add <name>` (step 9) |
| `msgraph-<name>` | a Microsoft 365 sign-in (refresh token) | `uv run ariel calendar connect <name> …` (step 9) |

Check with `cut -d= -f1 ~/ariel-data/secrets.env` (names only).

## 6. Services

### macOS: LaunchAgents

```
mkdir -p ~/ariel-data/logs
cp ~/ariel/deploy/uranus/lan.sol.ariel.plist ~/ariel/deploy/uranus/lan.sol.ariel.nightly.plist ~/Library/LaunchAgents/
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/lan.sol.ariel.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/lan.sol.ariel.nightly.plist
curl -s localhost:8740/health
```

The plists hold `/Users/boris/...` paths: adjust them if the user name differs.

**Firewall exception** for Ariel's Python. Homebrew's Python runs as an inner `Python.app`. Restart Ariel
afterwards (the exception only covers new sockets), and **redo it after every Homebrew Python upgrade**:

```
PY="$(dirname "$(readlink -f ~/ariel/.venv/bin/python)")/../Resources/Python.app"
sudo /usr/libexec/ApplicationFirewall/socketfilterfw --add "$PY"
sudo /usr/libexec/ApplicationFirewall/socketfilterfw --unblockapp "$PY"
launchctl kickstart -k gui/$(id -u)/lan.sol.ariel
```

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

Ollama runs from the Ollama app at login. With FileVault, the unlock at boot logs in and starts it.

### Linux: systemd units

`/etc/systemd/system/ariel.service`:
```
[Unit]
Description=Ariel
After=network-online.target ollama.service
Wants=network-online.target

[Service]
User=boris
WorkingDirectory=/home/boris/ariel
Environment=ARIEL_HOST=0.0.0.0 ARIEL_PORT=8740 ARIEL_HOST_CODE=0xV102
ExecStart=/home/boris/ariel/.venv/bin/python -m ariel serve
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

`/etc/systemd/system/ariel-nightly.service` and `ariel-nightly.timer`:
```
[Unit]
Description=Ariel nightly (diary, encrypted backup, consolidation)

[Service]
Type=oneshot
User=boris
WorkingDirectory=/home/boris/ariel
ExecStart=/home/boris/ariel/.venv/bin/python -m ariel nightly
```
```
[Unit]
Description=Ariel nightly at 03:30

[Timer]
OnCalendar=*-*-* 03:30:00
Persistent=true

[Install]
WantedBy=timers.target
```
Then `sudo systemctl daemon-reload && sudo systemctl enable --now ariel ariel-nightly.timer`.

On Linux, set `ARIEL_AGE=/usr/bin/age` in both units: the nightly job defaults to Homebrew's path.

## 7. Network

| Where | Setting |
|---|---|
| **Router** (Proximus) | DHCP reservation for the new machine's **real** MAC address (currently Uranus = `192.168.1.46`, MAC `10:B5:88:6D:DD:A1`) |
| **AdGuard** (Europa) | DNS rewrite `uranus.sol.lan` → the new IP |
| **NPM** (Io) | proxy host `ariel.sol.lan` → `http://<new IP>:8740`, **websockets on**, `*.sol.lan` certificate, Force SSL, Advanced: `proxy_buffering off;` so replies and voice stream |
| **Earth** | `ssh-keyscan` the new host and **check the fingerprint** before trusting it; update `known_hosts` |
| **Phones / iPad** | must trust the mkcert root CA (already, for the other `*.sol.lan` services). The microphone needs `https://ariel.sol.lan`, not the IP |
| **Tailscale** | Sol's subnet route covers the LAN, so nothing to do for a machine on 192.168.1.0/24 |

## 8. Backups to Sol

1. On the new machine, create the upload key:
   `ssh-keygen -t ed25519 -N "" -C ariel-backup@uranus -f ~/.ssh/ariel_backup`.
2. Trust Sol's host key after checking its fingerprint, `SHA256:2ASpKrNs/sdjVLaWvCIRlPf4on6IP3EHbt4M6uRcg6c`:
   `ssh-keyscan -t ed25519 192.168.1.45 >> ~/.ssh/known_hosts`.
3. On Sol, the receiver must exist at `/usr/local/bin/ariel-backup-receive` (from
   [sol/ariel-backup-receive](sol/ariel-backup-receive), mode 755). In root's `authorized_keys`
   (`/etc/pve/priv/authorized_keys`), **replace** the old `ariel-backup@uranus` line with the new key
   and the new IP:
   ```
   command="/usr/local/bin/ariel-backup-receive",restrict,from="<new IP>" ssh-ed25519 AAAA… ariel-backup@uranus
   ```
   Back the file up first, and record the change in the `sol` repo.
4. Test: `uv run ariel backup` → "stored …". Then do a **real restore test** (step 4 procedure on a copy).

## 9. Accounts and calendars

| Service | What to do |
|---|---|
| **Anthropic** | Console: API key for this machine and a **monthly spend limit** on its workspace. **Web search** must be enabled for the organisation (D11). |
| **ElevenLabs** | Plan: the free one is for tests, so daily voice needs a paid plan. Her voice is the designed voice **"Ariel"** `zQzu7e27FKnjFswCra71` (`ARIEL_VOICE_ID`), model `eleven_v4_turbo`. The voice belongs to the account, so keep the same account. |
| **Google calendar** | calendar.google.com → ⚙ Settings → the calendar on the left → *Integrate calendar* → **Secret address in iCal format** → `ariel calendar add personal` |
| **Outlook.com** | outlook.com → ⚙ → Calendar → *Shared calendars* → *Publish a calendar* → "Can view all details" → **ICS** link → `ariel calendar add outlook` |
| **Work Microsoft 365** (can't publish outside the organisation) | Entra admin center → *App registrations* → New: "Ariel (personal assistant)", **single tenant**, no redirect URI. *Authentication* → **Allow public client flows: Yes**. *API permissions* → Microsoft Graph → **Delegated → Calendars.Read** (+ admin consent if the tenant requires it). Note the **tenant id** and **client id**. Check that no Conditional Access policy blocks the device code flow. Then `ariel calendar connect work --tenant <tenant id> --client <client id> [--busy-only]`, open the link shown, enter the code, sign in. The same app registration works for a new machine: just sign in again. |
| **Uptime Kuma** (Callisto) | HTTP monitor on `https://ariel.sol.lan/health` |
| **Orrery Home** (Jupiter, port 3012) | the home lab tool (D15) reads its snapshot, no login. If Orrery Home moves, set `ARIEL_ORRERY_URL`. Alerts and updates are read from Thebe (`ARIEL_NTFY_BASE`, default `http://192.168.1.41:8081`), topics `sol-alerts` and `sol-updates`. |
| **Thebe** (ntfy) | nightly failures go to topic `sol-alerts` (`ARIEL_NTFY`). The morning brief and nudges go to topic **`ariel`** (`ARIEL_NOTIFY_URL`, default `http://192.168.1.41:8081/ariel`). In the ntfy app on the phone, subscribe to `ariel` on the Thebe server. Optional settings: `ARIEL_BRIEF_TIME` (07:30), `ARIEL_REVIEW_TIME` (`sun 18:00`), `ARIEL_QUIET_HOURS` (22:00-08:00), `ARIEL_MAX_NUDGES` (3), `ARIEL_OPEN_URL`. |

## 10. Check that she's back

- [ ] `uv run pytest -q` passes (and `node --test "tests/*.test.mjs"` if Node is installed)
- [ ] `curl https://ariel.sol.lan/health` → `{"ok":true}` from Earth
- [ ] sign in at `https://ariel.sol.lan`; press **NEW**; she answers and knows who I am (the memory came back)
- [ ] `/memory` and `/work` show the memories and projects
- [ ] **VOICE.ON**: she speaks. **TALK**: she hears. On `/voice`, **CONVERSATION** works.
- [ ] `uv run ariel calendar show 7` lists real events
- [ ] ask her "is everything ok in the lab?": she lists Sol, the VMs and the services
- [ ] `uv run ariel brief --push` reaches the phone (topic `ariel`), and tapping it opens Ariel
- [ ] `uv run ariel backup` → stored on Sol, and a restore test from that copy passes
- [ ] trigger the nightly job once (`launchctl kickstart …` or `systemctl start ariel-nightly`) and
      check `~/ariel-data/nightly.json` reports no failures

## 11. Retire the old machine

1. On Sol: make sure only the **new** `ariel-backup@uranus` line is in `authorized_keys`.
2. On the old machine: delete `~/ariel-data` (secrets and memory), `~/.ssh/ariel_backup`, and the
   LaunchAgents.
3. Anthropic Console: revoke the old machine's API key. ElevenLabs: revoke it too if it had its own key.
4. Remove the old DHCP reservation, and update AdGuard and NPM if not done yet.
5. Write the migration in [../CHANGELOG.md](../CHANGELOG.md) and in the `sol` repo (D4: the hardware
   under Uranus changed).
