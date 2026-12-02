# Architecture

This document describes how TAKVPS is structured, how the layers fit together,
and how the app works end-to-end. For "how to set up a dev env and write code",
see [DEVELOPMENT.md](./DEVELOPMENT.md).

## The one-paragraph model

TAKVPS is a **client-only** VPS manager. The app runs on the user's device
(phone, desktop, or browser). It opens an SSH/SFTP connection directly to the
user's server — there is no backend, no relay, no agent on the server. Every
command the app runs travels over that SSH connection. The user's credentials
live in an encrypted vault on the device. The UI is built with **Flet**
(Flutter-for-Python); the transport is **asyncssh**; secrets are encrypted with
**cryptography** (Fernet + scrypt).

## Top-level layout

```
main.py            # entry point: SettingsStore → AppContext → Shell → first screen
pyproject.toml     # project metadata + [tool.flet] (org/product) + [tool.flet.android]
requirements.txt   # adds flet-charts + pytest (not in pyproject — see WORKFLOWS_IDEAS)
Dockerfile         # multi-stage web image (flet build web → nginx:alpine)
docker/nginx.conf  # SPA-aware nginx config for the web build
core/              # foundations: errors, EventBus, models, SSHClient, tunnels, fmt
ui/                # presentation: Shell, AppContext, theme, pages/, components/
services/          # ~70 domain modules (pure logic) + services/ai/ subpackage
storage/           # JSON/JSONL stores + the encrypted Vault
assets/            # app icon + splash
tests/             # pytest suite (~854 tests)
scripts/           # dev + release helper scripts
docs/              # this file, DEVELOPMENT, roadmaps
.github/workflows/ # tests, signed/unsigned APK, web+Docker, Windows
```

### What is *not* part of the project

`build/`, `download/`, `upload/`, `tool-results/`, `skills/`, `.venv/`, `.env`,
and IDE/OS cruft are all gitignored — they're build outputs, runtime scratch,
or local dev state. The `.gitignore` documents each.

## Entry point + boot flow (`main.py`)

`main.py` defines `async def main(page: ft.Page)` and calls `ft.run(main)`. The
boot sequence:

1. **Page setup** — title, padding=0, desktop window 1000×750 (min 400×600),
   and a `page.pop_dialog` monkey-patch so an empty dialog stack never crashes.
2. **Load settings** — `store = SettingsStore()` reads
   `~/.takvps/settings.json` (or `$FLET_APP_STORAGE_DATA`).
3. **Apply theme** — `theme.apply(page, s.theme_mode, s.preset, s.accent, s.language)`.
4. **Build context + shell** — `ctx = AppContext(page, store)` then
   `shell = Shell(ctx)`. The Shell constructor also creates the
   `EditorController`, `TerminalController`, `ChatController` and stashes them
   on `ctx`.
5. **Cross-wire shell ↔ context** — `page._takvps_shell = shell` (so Settings
   can force a full re-render); `ctx.navigate = shell.select_key`;
   `ctx.refresh_ui = shell.refresh`; `ctx.palette_pages = ...`.
6. **Subscribe to events** — `ctx.bus.subscribe(CONNECTION_STATUS, shell.on_status)`
   (the connection banner) and `ctx.bus.subscribe(SYSINFO_EVENT, ...)`.
7. **App-lock gate** — if `ctx.applock.enabled`, show the PIN screen first;
   otherwise `await start()`.
8. **`start()`** — selects the `servers` page; if `connect_on_launch` +
   `last_connection_id` exist, connects and jumps to `overview`; then
   `ctx.sync_alerts()`.
9. **First-run tour** — a 4-card intro ending in a language picker. Picking a
   language re-applies the theme + calls `shell.render()` for a full re-render
   so nav labels update live.
10. **Lifecycle relock** — on app pause, record `hidden_at`; on resume, if the
    app was backgrounded longer than `ctx.applock.timeout`, re-lock.

The first visible screen is either the lock screen (app-lock on) or the
**Servers** page (or Overview if auto-connect succeeded).

## The four layers

```
┌──────────────────────────────────────────────────────────┐
│  ui/          presentation (Flet controls)                │
│   Shell, AppContext, theme, pages/, components/           │
├──────────────────────────────────────────────────────────┤
│  services/    domain logic (pure Python — no Flet)        │
│   parsers, command builders, the risk classifier,         │
│   the installer framework, the AI client, i18n            │
├──────────────────────────────────────────────────────────┤
│  storage/     persistence (JSON/JSONL + encrypted Vault)  │
│   SettingsStore, Vault, ConnectionStore, ...              │
├──────────────────────────────────────────────────────────┤
│  core/        foundations (no third-party UI deps)        │
│   SSHClient (asyncssh), errors, EventBus, models, tunnels │
└──────────────────────────────────────────────────────────┘
```

The dependency direction is **downward only**: `ui` imports `services` +
`storage` + `core`; `services` imports `storage` + `core` (and lazily other
services — see `profiles.py`); `storage` imports `core`; `core` imports
nothing from the layers above. `services/i18n.py` is a leaf (no app imports).

## `core/` — foundations

| File | Role |
|---|---|
| `errors.py` | `TakError` base + subclasses (`AuthError`, `HostKeyRejected`, `HostKeyChanged`, `CommandTimeout`, `SftpError`…). **`translate(exc)`** funnels every asyncssh/asyncio/OSError into the right `TakError` with a user-safe message — the UI never shows a raw traceback, never leaks secrets. |
| `events.py` | `EventBus` (tiny async pub/sub: `subscribe(topic, fn)` returns an unsubscribe; `publish(topic, *args)` awaits awaitable handlers). `CONNECTION_STATUS = "connection.status"`. |
| `models.py` | Plain dataclasses, no third-party imports: `Credentials` (host/port/username/password/private_key/passphrase/jump chain/keepalive/socks_proxy; secrets `repr=False`), `RemoteEntry` (one SFTP entry), `parse_longname`. |
| `ssh_client.py` | `SSHClient` built on asyncssh. `Status` enum, `RunResult` (stdout/stderr/exit_code + `.ok`), `PtyShell`. `connect` (TOFU host-key verify + persist), `_dial` (jump-host chaining via `tunnel=`, SOCKS via the hand-rolled `services/socks_proxy.py`), `_watchdog` (exponential-backoff reconnect), `run`/`stream`/`run_stream` (sudo via `sudo -S -p '' sh -c <quoted>`), `open_shell`, SFTP ops (listdir/stat/mkdir/remove/rename/chmod/read_file/write_file/download/upload/copy/move/folder_size/replace/exists/read_head), `forward` (local port forward bound to 127.0.0.1 only). All low-level exceptions funneled through `translate()`. |
| `tunnels.py` | `TunnelManager` runtime manager for active local port forwards (`start(spec)`/`stop(id)`/`stop_all()`). Bound to one SSH connection; `stop_all()` on disconnect. |
| `fmt.py` | `human_size`, `human_duration`, `time_ago`, `fmt_mtime`. |

## `storage/` — persistence

All data lives under `data_dir()` (`$FLET_APP_STORAGE_DATA` or `~/.takvps`).
Stores write JSON / JSONL files there, atomically
(`storage/fsutil.py:atomic_write` — writes `<name>.tmp` then `os.replace`,
mode 0o600 when `private=True`).

| Store | File | Format | Notes |
|---|---|---|---|
| `SettingsStore` | `settings.json` | JSON | The root store. `Settings` dataclass (theme, language=`fa` default, nav_order, thresholds, alert_channels, backup_destinations, dns_providers, onboarding_done, custom_metrics, known_hosts…). One-time `preset=="default"→"takvps"` brand migration. |
| `Vault` | `vault.json` + `vault.key` | JSON + raw key | Fernet (AES-128-CBC + HMAC-SHA256). One 256-bit master key encrypts every secret. **Two modes:** `device` (key in owner-only file — default) and `passphrase` (key wrapped with scrypt-derived KEK, key file removed). `encrypt_with_passphrase`/`decrypt_with_passphrase` (scrypt N=2¹⁵) reused for exports/bundles. |
| `ConnectionStore` | `connections.json` | JSON | `ConnectionProfile` (secrets stored only as `*_enc` vault tokens). `validate` (incl. jump-host loop detection), `save`/`credentials`, `export_encrypted`/`import_encrypted`. |
| `AppLockStore` | `applock.json` | JSON | PIN hash + salt + failure count + timeout. |
| `AIProfileStore` | `ai_profiles.json` | JSON | `AIProfile` (provider, base_url, api_key_enc, model, mode…). |
| `PromptStore` | `ai_prompts.json` | JSON | Saved AI system-prompt overrides (per-server). |
| `ChatStore` | `chats/` dir | JSON files | Per-conversation message history. |
| `DbProfileStore` | `db_profiles.json` | JSON | Saved DB connection profiles. |
| `SnippetStore` / `RunHistory` | `snippets.json` / `snippet_runs.jsonl` | JSON / JSONL | Snippets + deploys + packs; run history. |
| `ActivityLog` | `activity.jsonl` | JSONL | Tamper-evident chained-hash log (`prev_hash`+`hash` via `services/audit_chain`). `MAX_LINES=3000`/`KEEP=2000` trim. `verify()` → `VerifyResult[]`. |
| `fleet_history.py` | `fleet_history.jsonl` | JSONL | Multi-server run history. |

**`SettingsStore` ↔ `AppContext`:** `AppContext.__init__` takes the
`SettingsStore` and reads `store.data` for everything live-configurable
(interval, thresholds, language, theme, safe_mode, alert_channels,
custom_metrics…). Settings are read **lazily via lambdas** inside the
pollers/alerters so a Settings change takes effect without rebuilding those
objects.

## `services/` — domain logic (pure)

> **Convention:** modules that build commands or parse output are **pure
> logic** (no Flet/asyncssh imports) → unit-testable with fixture strings.
> The page injects `ctx.ssh` and runs the command. Modules that need the
> network wrap a thin `async def call(...)` around a pure
> `build_request(...)` (the notifiers/dns pattern).

**SSH / connection layer:** `sysinfo.py` (`fetch(ssh)` → `SysInfo`),
`socks_proxy.py` (hand-rolled SOCKS4/5 client handshake — asyncssh has none),
`tunnels.py` (`TunnelSpec`/`validate`/`FavoritesStore`),
`sshkeygen.py` (keypair generation via `cryptography` locally).

**Monitoring / alerts / notifications:** `monitor.py` (pure `MONITOR_CMD`
one-round-trip `/proc` snapshot + `parse_snapshot` + `MonitorState` with
counter→rate deltas + rolling deques; `MonitorPoller` shells out + backs off),
`alerts.py` (`AlertEngine` debounce + `AlertRunner` background loop),
`notifiers.py` (pure `build_request` → `send` one-liner; Telegram/Discord/ntfy/
Pushover/webhook; `encrypt_config`/`decrypt_config` with `ENC_PREFIX="enc:"`),
`charts.py`, `health.py`.

**Files / editor / transfers:** `files.py` (pure path helpers + perms + sort +
parse_du), `editor.py` (pure decode/encode + tokenizer for 12+ languages +
find/replace), `envfile.py` (pure `.env` parser), `recyclebin.py`,
`transfers.py` (`TransferQueue`), `transfer_history.py`, `folder_transfer.py`
(pure folder sync planning).

**Packages / docker / nginx / network / security:** `packages.py` (pure
apt/dnf/yum/pacman/apk abstraction), `docker.py` (pure parsers + command
builders), `nginx.py`, `firewall.py` (pure ufw/firewalld + `ufw_delete_guard`
that blocks deleting the SSH rule), `network.py`, `processes.py`, `logs.py`,
`cron.py`, `systemd.py`, `users.py`, `reverse_proxy.py`, `wireguard.py`,
`k8s.py`, `dbs.py`, `hardening.py` (a `CATALOG` of one-tap hardening actions),
`redact.py` (pure secret redaction).

**Service-installer framework:** `service_installer.py` (`CatalogEntry`,
`Instance`, `InstanceStore`, `ConfigField`/`ConfigFile`/`ContentDir`, command
builders, `substitute`, config parsers, `parse_status`; `TOOLS = ("game_servers",
"selfhosted", "mail", "static_sites", "hardening", "stacks")`), `runner.py`
(`Step`/`StepResult`/`RunReport`, `Runner` streams output via `ssh.run_stream`,
stops on first non-ignored failure, handles cancel), `game_servers.py` /
`selfhosted.py` / `mail_server.py` / `static_sites.py` (each ships a `CATALOG`),
`installplan.py`, `deploy.py`.

**AI assistant (`services/ai/`):** `providers.py` (OpenAI/Anthropic/Gemini/Ollama
request builder + SSE parser), `tools.py` (native tool-calling +
`validate_command_safety`), `client.py` (httpx streaming), `chat.py` (`Msg`,
block splitting, context building with redaction, system prompt). Plus
`ai_routing.py` (prefers a local Ollama on the same network) + `chat_branch.py`
(conversation branching).

**The v1.7 services:** `certificates.py` (pure Let's Encrypt/certbot manager),
`dns.py` (pure DNS records manager — Cloudflare/Porkbun/DigitalOcean,
`build_request`→`call` split, encrypted provider configs), `stacks.py`
(multi-container compose stacks), `profiles.py` (capture + replay server setup;
lazy-imports tool modules to avoid circular imports), `onboarding.py` (pure
7-step checklist), `statuspage.py` (pure HTML generator + deploy steps).

**Other:** `app_bundle.py` (encrypted full-state export/import), `applock.py`
(pure PIN hashing), `audit_chain.py` (pure tamper-evident hash chain),
`fleet_runner.py`/`fleet.py`, `backups.py` (+ off-server destination specs),
`terminal.py`/`mouse.py`/`term_search.py`/`tmux.py`/`wcwidth.py` (terminal
emulator internals), `snippets.py`, `palette.py`, `myket.py`, `packs.py`.

## `ui/` — presentation

### `ui/shell.py` — the responsive Shell + navigation

- **`Dest` dataclass** (`key, label, icon, build: Callable[[], ft.Control]`) —
  one per page. `build()` is invoked lazily on each render.
- **`LIVE_KEYS`** — the page keys rebuilt on connection-status / sysinfo events.
  `refresh()` only rebuilds if `self.key in LIVE_KEYS`.
- **`BADGE_KEYS`** — nav icons with a count badge (alerts, activity).
- **`Shell._destinations()`** builds the `reg` dict of all `Dest`s, then orders
  them by `store.data.nav_order` (persisted, user-rearrangeable). Includes
  migration logic that inserts new pages into older saved orders + forces
  `tools` into the first `BOTTOM_SLOTS=4` so it's reachable from the phone
  bottom bar.
- **Navigation:** `select_key(key)` → linear scan → `_select(i)` → `render()`.
- **`render()`** — detects wide vs. phone via `PHONE_MAX_WIDTH`; rebuilds dests
  if the language changed since last render (live RTL/LTR switch, preserving
  the current page by **key** not index); wraps page build in try/except that
  shows a friendly "This page failed to load" card on construction errors.
  Wide = scrollable sidebar (90px, label size 11 for Persian glyph room) +
  optional Files side panel. Phone = `NavigationBar` with 4 destinations + a
  "More" drawer listing all dests; extended FAB ("Ask AI").
- **`_sync_poller()`** — after every render: `ctx.poller.set_active(self.key ==
  "monitor")` (the monitor only polls while visible), `ctx.terminal.set_visible`,
  fires `page_hooks`.

### `ui/context.py` — `AppContext` (the central state)

`APP_VERSION = "1.7.0"` (single source of truth). `SYSINFO_EVENT = "sysinfo"`.

`AppContext.__init__` constructs and holds **everything**: `page`, `store`,
`vault`, `conns`, `bus`, `ssh` (wired with the `trust` host-key callback +
`_persist_hosts`), `active` connection + `sysinfo`, the monitor state + poller,
`applock`, `alerts` (`AlertRunner`), `tunnels`, all the stores (ai_profiles,
ai_prompts, chats, activity, snippets…), the transfer queue + history, and
`_sudo_pw` (memory only, cleared on connect/disconnect). Hooks set later by the
Shell: `chat`, `open_chat`, `save_snippet`, `open_editor`, `navigate`,
`refresh_ui`, `palette_pages`, `page_hooks`, `system_notify`.

Key methods:
- **Connection lifecycle:** `connect(p)` (per-connection PIN gate →
  `ensure_unlocked()` → `conns.credentials(p, vault)` → `fill_password()` →
  `ssh.connect()`; on success sets `active`, resets `files_state`, saves
  `last_connection_id`, `refresh_sysinfo()`, `sync_alerts()`). `disconnect()`,
  `reconnect()`, `test(creds)` (throwaway SSHClient, nothing saved).
- **Sudo:** `get_sudo()` (root/passwordless → no pw; cached `_sudo_pw`; asks
  once). `run_privileged(cmd)` (root → plain; else sudo with pw; forgets pw on
  `WRONG_SUDO`). `write_privileged(path, data)` — uploads to
  `/tmp/.takvps-<id>` then `sudo install -m <mode> -o <owner> -g <group>` into
  place (the standard pattern for writing root-owned files; avoids
  `tee`/heredoc-as-root).
- **Risk gating:** `gate_risk(title, commands)` — classifies each command with
  `services.risk.classify`, picks the worst, routes to `ask_typed` (dangerous),
  `ask_yes_no` (destructive / Safe-mode writes), or no-op (safe). The
  human-in-the-loop safety net for both the AI and the fleet runner.
- **Dialogs (async, Future-based):** `trust(host, fp, changed_from)` (loud red
  warning on changed key), `ask_text`, `ask_yes_no`, `ask_typed` (type-a-word
  destructive confirm), `safe_confirm`, `ensure_unlocked` (vault passphrase
  unlock, scrypt off the UI thread via `asyncio.to_thread`).
- **Alert dispatch:** `_on_alert(a)` → push to `alert_history` (cap 50), bump
  `_alert_count` badge, `notify()`, fire-and-forget
  `_dispatch_alerts(a)` → `notifiers.dispatch(a, chans)` with channels
  decrypted from the vault.
- **Activity logging:** `log_action(cmd, exit_code, source)` →
  `activity.add(...)` with `redact(cmd)` + `classify(cmd).level`.

### `ui/theme.py`

Design tokens (`SPACE`, `RADIUS`, `ELEVATION_*`, `ICON_SIZE*`, `MIN_TAP`,
`PHONE_MAX_WIDTH`); `PRESETS` (default, takvps, midnight, amoled, nord,
dracula, solarized); `TAKVPS_DARK`/`TAKVPS_LIGHT` hand-built `ColorScheme`s
(neon green `#6ef535` + cyan `#13e6fc`). `state_color(state, role)` +
`status_to_state(status)` map arbitrary status strings to 7 semantic states
with container/on/plain roles — pages never hard-code `ft.Colors.GREEN`.
`register_persian_fonts(page)` (Vazirmatn from jsDelivr, system fallback).
`apply(page, mode, preset, accent, language)` builds the scheme + sets RTL when
`language=="fa"` + sets the Persian font.

### `ui/pages/` (43 pages)

Grouped by area: **hub** (`overview`, `tools`, `quick`, `settings`,
`onboarding`), **servers** (`connections`), **files/editor/terminal** (`files`,
`editor`, `terminal`, `envedit`, `config_diff`, `transfers`), **monitoring**
(`monitor`, `health`, `diskusage`, `alerts`, `activity`), **server managers**
(`services`, `cron`, `packages`, `docker`, `nginx`, `logs`, `firewall`,
`processes`, `network`, `users`, `proxy`, `wireguard`, `k8s`, `tunnels`,
`databases`), **installer-framework tools** (`game_servers`, `mail`,
`selfhosted`, `static_sites`, `hardening`, `stacks`, `certificates`, `dns`,
`profiles`, `statuspage`), **AI/snippets/fleet/backups** (`chat`, `snippets`,
`fleet`, `backups`), **misc** (`lock`, `placeholder`).

### `ui/components/`

`common.py` (the widget library: `toast`, `refreshable`, `confirm`,
`empty_state`, `card`, `section_header`, `status_pill`, `skeleton_row`/
`skeleton_list`, `loading_state`, `error_state`, `page_header`,
`ConnectionBanner` — all pull from `ui.theme` tokens),
`installer_wizard.py` (the shared install wizard: catalog browse → detail →
preflight → confirm → streaming runsheet), `installflow.py`, `runsheet.py`,
`livelog.py`, `gauge.py`, `palette.py` (`open_palette` — the command-palette
search dialog).

`ui/page_help.py` — `get_help(key, lang)` returns Persian or English help text
per page (shown by the topbar "?" button).

## Cross-cutting concerns

### i18n — `services/i18n.py`

- `TRANSLATIONS` dict (~4,400 English→Persian entries) at the top.
- **`translate(text, language="en")`** = `TRANSLATIONS.get(text, text)` for
  `fa`, else passthrough. This is `_t()` used everywhere:
  `_t = lambda s: translate(s, lang)`.
- **`is_rtl(language)`** = `language == "fa"`.
- **Smart digits:** `to_persian_digits` (U+06F0..U+06F9),
  `looks_technical` (regex for URLs/IPv4/`:port`/`v1.2.3`/`%`),
  `smart_digits(text, language)` = translate then convert digits only if not
  technical (Western digits in a Latin context — W3C ALREQ).
- **`mirror_icon(name, language)`** swaps directional icons for RTL.
- **`font_for(language)`** returns `"Vazirmatn"` for fa.

### Alert / notification pipeline

Detection → channels:
1. `AlertRunner` loops every `alert_interval` s while active: runs `MONITOR_CMD`
   + `systemctl is-active <services>`, feeds `AlertEngine.evaluate(...)` which
   fires an `Alert` only after `consecutive=2` bad checks + per-key
   `cooldown=1800` s.
2. `AlertRunner.on_alert` → `AppContext._on_alert(a)`: push to `alert_history`,
   bump badge, `notify()` (toast + `system_notify` OS hook).
3. If `alert_channels` non-empty, fire-and-forget
   `_dispatch_alerts(a)` → `notifiers.decrypt_config(c, vault)` per channel →
   `notifiers.dispatch(a, chans)`.

### Bundle export/import — `services/app_bundle.py`

`collect_bundle(...)` gathers all serializable state, **decrypts secrets from
the vault** so they can be re-encrypted with the user's bundle passphrase
(plaintext never touches disk in that form). `encrypt_bundle`/`decrypt_bundle`
use the same scrypt+Fernet scheme as the connections export. `apply_bundle(...)`
**merges** (does not clear) into the stores; IDs remapped to avoid collisions;
device-specific fields (`known_hosts`, `ai_active_profile`, `download_dir`)
excluded. Pure — fully testable with fakes.

### Monitor poller

`MonitorPoller` polls only while `set_active(True)` (driven by
`Shell._sync_poller` when the Monitor page is visible). `poll_once()` runs
`MONITOR_CMD` (one SSH round-trip reading `/proc/stat`, `/proc/meminfo`,
`/proc/loadavg`, `/proc/net/dev`, `/proc/diskstats`, `df`, `who`, `ps` top
CPU/mem, thermal zones) + each user-defined custom metric; parses into a
`Snapshot`, feeds `MonitorState.update()` which turns counters into rates
(CPU%, net B/s, disk B/s) + appends to rolling deques. Never overlaps polls;
backs off `delay * 2^min(failures,3)` (capped 30 s) on errors.

### Risk classifier — `services/risk.py`

`classify(cmd) -> Risk` (level ∈ safe/writes/destructive/dangerous +
`sensitive` flag + `reasons` + `explanation` + `needs_approval`).
Conservative: unknown commands default to `writes`. Hand-written `_HANDLERS`
for `rm`/`find`/`sed`/`chmod`/`dd`/`systemctl`/`service`/`docker`/`git`/`apt`/
`dnf`/`pacman`/`apk`/`dpkg`/`rpm`/`crontab`/`curl`/`wget`/`journalctl`/`ip`/
`mount`/`ufw`/`tee`/`awk`/`mysql`/`psql` — each knows its read vs write vs
destructive vs dangerous verbs (e.g. `systemctl stop ssh` is dangerous because
it can lock you out; `rm --no-preserve-root` / `rm ~` is dangerous;
`curl | sh` is dangerous). Strips wrappers (`sudo`/`doas`/`env`/`timeout`/
`xargs`…), recurses into `sh -c` inner commands (depth-limited), detects
command substitution, fork bombs, redirects onto disk devices / critical files.
Pure Python — heavily unit-tested. Consumed by `AppContext.gate_risk()` and
`fleet_runner.snippet_command_for_fleet`.

## Design patterns (recap)

- **`_t()` translation helper** in every page/service.
- **AppContext-as-singleton** — one instance holds the whole state graph.
- **Pure service / thin page** — `cmd_*`/`parse_*` are pure; pages inject
  `ctx.ssh`. Network services split `build_request` (pure) → `send` (one call).
- **`Dest` navigation** — a page = a `Dest` entry + (optional) `LIVE_KEYS`/
  `FAB_KEYS` membership + a tile in `tools.py:TOOLS`.
- **`page._takvps_shell`** — the Shell stashed on the page so non-Shell code
  can trigger `shell.render()`.
- **Live language switching** — `Shell.render()` rebuilds dests on language
  change, preserving the current page by key.
- **Vault + `ENC_PREFIX="enc:"`** for outbound-channel/backup/DNS configs.
- **`gate_risk`** human-in-the-loop for AI + fleet.
- **`write_privileged`** = SFTP to `/tmp/.takvps-<id>` + `sudo install`.
- **Pollers gated on visibility** (`set_active`) to avoid burning SSH
  round-trips off-screen.
- **Tamper-evident activity log** (hash chain) — tamper-evident, not
  tamper-proof.
- **`translate(exc)`** error normalization — the UI never shows a raw
  traceback.

## Build + release

Five GitHub Actions workflows (`.github/workflows/`):

| Workflow | Produces |
|---|---|
| `tests.yml` | pytest on Python 3.10/3.11/3.12 + a `py_compile` syntax gate. |
| `android-apk.yml` | Signed release APK (needs keystore secrets). |
| `android-apk-unsigned.yml` | Unsigned release APK fallback (no secrets). |
| `web-build.yml` | Web bundle artifact + `ghcr.io/<owner>/takvps-web` Docker image + optional VPS rsync. |
| `windows-build.yml` | Native Windows `.exe` zip + release attach on `v*` tags. |

A unified `release.yml` (one tag → all builds → one Release) is the top
roadmap item in [WORKFLOWS_IDEAS.md](./WORKFLOWS_IDEAS.md).
