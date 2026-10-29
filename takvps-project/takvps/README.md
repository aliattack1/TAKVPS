# TAKVPS
Client-only SSH/VPS manager (Flet + asyncssh). No backend; nothing installed on servers.

## Run (desktop)
    pip install -r requirements.txt
    flet run main.py

## Test
    pytest

## Build APK
    flet build apk
`cryptography` (asyncssh's only native dependency) is resolved from pypi.flet.dev.

## Phase 2 notes
- Credentials are encrypted at rest (Fernet). Default: key in app-private storage;
  optional passphrase mode (Settings → Security). See `storage/vault.py`.
- Export/import is copy-paste text encrypted with a passphrase you choose.
- Jump host: pick another saved server in the editor; chains are supported.

## Phase 3 notes
- Monitoring uses one SSH round-trip per poll (`/proc`, `df`, `ps`); rates are computed on the phone.
- Polling runs only while the Monitor page is visible; history (120 samples) lives in memory only.
- Charts are a dependency-free bar sparkline (`ui/components/gauge.py`).

## Phase 4 notes
- File manager uses SFTP only (no shell parsing); folder sizes are computed on demand (`du -sk`).
- Transfers are sequential; downloads write `<name>.part` and uploads a temp name, then rename,
  so cancelled/failed transfers never leave a half-written real file.
- Android storage: downloads go to the download folder in Settings (default: app-private storage).
  Public folders need the system picker; use Transfers → “Save a copy…”.
- Delete is permanent until the Recycle Bin (Phase 13). `/`, home and top-level system folders are
  protected; deleting a folder needs a typed confirmation.

## Phase 5 notes
- Editor: monospace multiline TextField for editing; "highlighted view" (palette button) shows
  syntax colours + line numbers (read-only). Flet can't colour text inside an input.
- Save keeps permissions, warns if the file changed on the server, optional `.takvps.bak` backup.
- Not atomic: the file is rewritten in place over SFTP.

## Phase 6 notes
- Terminal = PTY shell (asyncssh) + a built-in VT100/xterm emulator (`services/terminal.py`), so
  vim/nano/less/htop render. Limits: no wide (CJK/emoji) widths, no mouse, no charset switching.
- Typing goes through a one-line field (sentinel trick) so soft keyboards work; Esc/Tab/Ctrl/arrows
  etc. are in the toolbar. Shell history = ↑/↓ (the remote shell's own history).
- Sessions live in memory: they end if the SSH connection drops (persistent tmux sessions: Phase 13).

## Phase 7 notes (AI chat)
- Bring-your-own-key, client-side only: OpenAI-compatible (OpenAI/OpenRouter/Groq/Together/vLLM/Ollama/
  LM Studio/llama.cpp), Anthropic, Google Gemini. API keys are vault-encrypted like SSH credentials.
- Modes: Suggest only (default) · Ask each time · Agent (auto-runs only commands classified read-only;
  everything else needs approval; dangerous ones always need typed confirmation). Step limit + Stop button.
- Command protocol is "structured fallback": the model proposes one ```bash block per step; the app
  classifies it, applies the mode's approval rule, runs it over SSH, and feeds the output back.
  Native provider tool-calling is not used yet.
- Secrets are redacted (keys, tokens, passwords, .env values, URL credentials) before anything is sent;
  "What will be sent?" shows the exact redacted payload.
- AI-run commands are recorded in `activity.jsonl` (source = "ai"); the Activity Log screen comes later.
- The risk classifier is a safety net for human review, not a sandbox.

## Phase 8 notes (Commands)
- Snippets: name, multi-line command, working dir, sudo, background, group, icon/colour, global or
  per-server scope; `{{variables}}` are asked before running and inserted **shell-quoted** (don't
  wrap placeholders in quotes). Run history is kept locally (output tail per run).
- Risk gate on every run: dangerous → typed confirmation, destructive → confirm, writes → confirm only
  in Safe mode. Sudo password is asked once per connection, kept in memory only.
- Background runs use `nohup` with a log in /tmp/takvps-logs (tmux/screen integration arrives with
  Persistent Terminal Sessions in Phase 13).
- Git Deploy: pull → build steps → restart (systemd/docker/compose/command) → health check; on failure,
  offer a rollback (`git reset --hard <previous commit>` + rebuild + restart).
- Packs: export/import as JSON text; every command is risk-checked in a preview; built-ins included.
- Stop sends SIGTERM to the remote process (OpenSSH 7.9+ honours it; older servers may keep running).

## Phase 9 notes (Services · Cron · Packages · Updates)
- Everything is a UI over the server's own tools (`systemctl`, `crontab`, apt/dnf/yum/pacman/apk/zypper);
  no agent installed. Servers without systemd show a clear message.
- Root actions use sudo (asked once per connection, memory only). Unit files and other root-owned files are
  saved through the editor with `sudo install` (upload to /tmp, then install), then offer `daemon-reload`.
- Cron: schedule builder + human description + next-run preview (server time); jobs can be disabled
  (kept as `#takvps-disabled#` lines); untouched lines are preserved byte-for-byte; every save keeps a
  local backup (last 10) and `crontab` itself validates the file.
- Updates: security vs normal split on apt/dnf/yum/zypper (others list together); changelog preview on apt;
  reboot-required flag; "Security only" and "Update all" always ask for confirmation.
- apt/dpkg lock and interrupted-dpkg errors get a plain-language hint.

## Phase 10 notes (Docker · Nginx)
- Both managers detect whether the tool is installed. If not, **nothing is installed until you confirm**:
  read-only preflight (distro, architecture, free disk, RAM, sudo, internet, conflicting software) → a plan
  showing packages, disk estimate, service changes and the exact commands → explicit "Install" → live
  progress → verification (`docker --version`, daemon status, optional hello-world; `nginx -t`, service status).
- Packages come from the distro's own repositories via the native package manager. No `curl | sh`, no
  third-party repositories. Docker on RHEL-like distros (not in default repos) is reported as unsupported
  rather than guessed. Adding your user to the `docker` group is an explicit opt-in (it is root-equivalent).
- Docker: containers/images/volumes/networks/compose via the Docker CLI's JSON output; live logs, inspect,
  shell-in-terminal, stats toggle, prune (volumes/everything need a typed confirmation). If your user isn't in
  the docker group, commands run through sudo.
- Nginx: reload/restart always run `nginx -t` first. Editing a config tests it after save and offers a
  rollback to the previous text; enabling/disabling a site is automatically undone if the test fails.
  Templates: static site, reverse proxy, PHP-FPM. Optional certbot helper (installs certbot only after you
  confirm; it edits the nginx config to add HTTPS + redirect).

## Phase 11a notes (Logs · Firewall · Processes · Network · Users & keys · Quick actions · Activity)
- Logs: journald presets + discovered /var/log files; load or follow live, filter (text/regex/case), severity
  colouring, pause, copy/export. Uses sudo only when the plain read is denied.
- Firewall: ufw and firewalld are editable; iptables/nftables are read-only on purpose. **SSH lockout guard:**
  rules that allow your connection's port cannot be deleted/denied, `ufw enable` first adds an allow rule for
  your SSH port, firewalld can't remove `ssh`/your port. Every change is confirmed and shows the exact commands.
- Processes: signals (TERM/KILL/HUP/INT/STOP/CONT), renice, search/sort; PID 1, the sshd daemon and kernel
  threads need a typed confirmation. Auto-refresh stops when you leave the page.
- Network: listening ports (public vs local), connections by remote IP, ping/traceroute/DNS, public-IP lookup
  (done by the server, clearly labelled).
- Users & keys: users/sudoers, authorized_keys viewer with SHA256 fingerprints, add (validated public keys only)
  and remove; removing your last key while you log in by key needs a typed confirmation. Failed-login analysis.
- Quick actions: update, clear caches, free memory, vacuum journal, reboot, shutdown (all confirm; power actions typed).
- Activity: state-changing commands (privileged commands, snippets, deploys, installs, AI-run commands, quick
  actions) are logged locally with source and risk. Read-only queries are not logged.

## Phase 11b notes (Backups · Alerts · All servers · Search · Safe mode · App lock)
- Backups: `tar -czf` of a server folder into a folder you choose (nothing installed), with excludes, a size/free-space
  check, optional download to the phone and an optional daily cron job (with delete-after-N-days). Existing backups listed.
- Alerts: CRITICAL thresholds (CPU/RAM/disk) + watched services, debounced (2 checks in a row) with a 30-min cooldown per
  problem, evaluated only while the app is running. In-app notifications; OS notifications are a hook (`ctx.system_notify`).
- All servers: parallel, read-only probes of every saved server (never prompts; unknown host keys / missing passwords are
  skipped with a clear note). CPU is load ÷ cores.
- Search everything: pages, servers, commands, plus services/containers/sites/files seen this session (fuzzy ranking).
- Safe mode now asks before EVERY write path (files, editor, cron, keys, signals…) on top of the risk gates.
- App lock: PIN (salted PBKDF2; never stored), delays after 5 wrong tries, re-locks after the chosen time in the
  background. It hides the app; it does not encrypt credentials (use the passphrase option). No biometrics yet.

## Phase 12a notes (Health · .env · Databases · Tunnels · Disk usage)
- Health score: computed on the phone from one read-only command + the package manager's update list; each penalty
  explains itself and taps through to the page that fixes it.
- .env editor: parses/edits only the lines you touch (comments, order, `export` preserved), masks secret-looking keys,
  never logs or sends values anywhere, and offers a service/container restart after saving.
- Databases: MySQL/MariaDB, PostgreSQL, SQLite, Redis through the server's own CLI tools. Passwords are vault-encrypted
  and sent on stdin to a `read` wrapper (never in argv). SQL is classified: reads run, writes ask, DROP/TRUNCATE/DELETE
  without WHERE need a typed RUN, file/program-touching statements (INTO OUTFILE, COPY … PROGRAM, LOAD_FILE, \!) are blocked.
  Dumps are gzip files created owner-only; restore needs a typed RESTORE. Query text is not written to the activity log.
- SSH tunnels: local forwards bound to 127.0.0.1 only; stop when the connection drops; favorites per server.
- Disk usage: drill-down with bars + cleanup assistant (package caches, journal, rotated logs, unused Docker data, unused
  packages/old kernels on apt). Docker volumes need a typed CLEAN. Shows how much space was actually freed.
