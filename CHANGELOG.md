# Changelog

All notable changes to **TAKVPS** are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

Planned work is tracked in [docs/PHASE14_IDEAS.md](./docs/PHASE14_IDEAS.md)
(features) and [docs/WORKFLOWS_IDEAS.md](./docs/WORKFLOWS_IDEAS.md) (CI/CD).

### Changed — Widget UI v4: full visual redesign + arm64-only APK

**APK size:** both APK workflows build `--target-platform android-arm64`
again (the setting existed in the old release.yml and was lost when the
workflows were replaced). The APK drops from ~180 MB to ~65 MB; arm64-v8a
covers every phone from ~2017 on.

**Widget redesign** — every one of the 19 layouts rebuilt against a proper
design system (Android app-widget quality tiers + Apple HIG widget rules),
not a reskin:

- Typography: a strict 4-step scale per widget — 12sp header/secondary,
  11sp captions (nothing smaller), 20sp values, 28-48sp hero numbers with
  tight line spacing. Before: arbitrary 10-16sp with no hierarchy.
- Spacing: token-based (`dimens.xml`) 12dp content padding + 8dp rhythm;
  48dp tap rows for processes/services, 48dp command buttons; 24dp gear
  top-right at 55% alpha.
- Corner radius: the background now follows `system_app_widget_background_
  radius` on Android 12+ (values-v31) so it nests inside the launcher's
  clip concentrically; 16dp fallback below.
- Status: geometric glyphs only (● running / ○ stopped / • other) with
  palette-driven colors — no more emoji marks that break across OEMs.
- New list style: hero counts ("3/4") instead of sentence summaries;
  container/game rows are name-only lines; meta moved to an 11sp footer
  ("3 running · 12s ago").
- Metric bars: 4dp height, palette-tinted fill + track at render time
  (API 31+ setColorStateList; static green below).
- Rings layout: donut + value side-by-side (44dp ring, 20sp value) instead
  of a bare circle stack.
- Clock/status: hero time bottom-left, zone+NTP as the accent line.
- Every widget: error text is now one diagnostic line (full text stays in
  the config screen), keeping tiles calm.

**Config screen redesign** — dark canvas (#0D1117) with rounded 16dp
section cards, accent overline labels, pill chips for theme + interval,
44dp accent dots, a live mini-widget preview that reflects the theme pick,
two-line server rows (name + user@host), and a full-width accent Save
button. Same logic, completely new presentation.

**Engineering:** Palette-driven colors everywhere (no hardcoded Ui.COLOR_*
left in widget bodies), `Metrics.levelColor(pct, palette)` for themed
levels, JVM test stubs for Palette, design audit in CI via the existing
compile check (82 classes).

### Added — Widget family v3: 19 widgets, every tool category + full personalization

The home-screen widget family grows from 7 to **19 kinds**, covering every
major tool category of the app, in multiple sizes, fully themeable — all
still fully client-side (one SSH round-trip per refresh, no server installs).

**New sizes for existing categories:**
- **Metrics rings (2×2)** — CPU + RAM as donut gauges drawn with
  android.graphics (rings read better than bars in a square).
- **Metrics + chart (4×3)** — the four live bars PLUS a CPU/RAM sparkline
  built from per-widget history (60-sample ring buffer), the home-screen
  twin of the Monitor page's charts.
- **Docker list (4×3)** — per-container state lines with live running/total.

**New categories:**
- **Fleet health (4×3)** — one colored line per server (all exported
  servers polled): load / RAM / disk / failed units / reboot flag, health
  classification matching `services/fleet.py`.
- **Health score (2×2)** — the 0-100 score with the top issue, weights
  mirroring `services/health.py`.
- **Updates (2×2)** — pending package updates + security count + reboot
  badge (apt/dnf/pacman/apk/zypper), like the Packages page headline.
- **Certificates (2×2)** — every Let's Encrypt cert with days-to-expiry
  (⚠ under 14d, ✗ expired).
- **Processes (4×2)** — top-5 CPU hogs; tap a row twice to kill (TERM),
  sudo-wrapped for password auth like the app.
- **Network (4×2)** — listening ports, established connections, top remote
  IPs, and an optional live ping target (set in config).
- **Services (4×2)** — failed systemd units with tap-twice-to-restart.

**New gadget types (not ports of app pages):**
- **Log watch (4×2)** — live `tail` of any file on the server (path + line
  count configurable per widget); the "glance at the log while it burns" tile.
- **Server clock (2×2)** — the server's local time + UTC offset + NTP sync
  flag, computed from the phone clock between SSH syncs; the ops tile for
  "what time is it THERE when my cron runs".

**Personalization (every widget):**
- 4 themes (Dark / Light / AMOLED pure black / Midnight blue), 6 accent
  colors, compact-text mode — per widget, mix and match across the screen.
- Config screen rewritten: theme + accent pickers with live restyle,
  per-type extras (log path/lines, ping target, kill toggle), and the
  widget kind shown in the title.

**UX details:**
- Every widget shows "updated Ns/m/h ago" so a stalled (Doze) widget is
  visibly stale instead of silently frozen.
- Two-tap confirmation on destructive actions (kill process / restart unit).
- Diagnostic error mode retained (first line on tiles, full text in config).
- English + Persian strings for all 19 kinds.

**Engineering:** one `RemoteCmd` module holds every new command + parser
(each one sh script emitting key=value lines — one exec per refresh);
`WidgetHistory` ring buffer + sparkline renderer; 19 new JVM parser tests
(which caught two real parser bugs before shipping: multi-value ping line,
services state read order); patcher + e2e render updated for 19 receivers.

### Added — Android home-screen widget (VPS health at a glance)
A native Android app widget showing the connected server's health score
(0-100, colored green/amber/red) on the device's home screen, without keeping
the app running.

- **Endpoint (`services/widget_endpoint.py`)** — the app deploys a tiny probe
  script + `/etc/cron.d` entry (every 5 min) + a Caddy/nginx site block to the
  VPS, publishing `widget.json` behind an unguessable 24-hex-char token URL.
  The probe's awk computes the **same score as the in-app Health page**
  (identical penalty tiers); a unit test cross-checks awk vs
  `services.health.compute()` on the same `HEALTH_CMD` output so they can
  never drift. Bare-IP hosts get an `http://` site (no TLS for IPs); domains
  get normal auto-HTTPS blocks.
- **Native widget (`native/android-widget/`)** — `AppWidgetProvider` +
  config activity in plain Java (no extra dependencies: `HttpsURLConnection`
  + `org.json`), 4×2 dark layout matching the app's theme, tap-to-refresh +
  30-min system refresh, networking on a background `HandlerThread` (never
  the main thread), per-widget URL in `SharedPreferences`, English + Persian
  strings (RTL-safe). Removed widgets clean up their prefs.
- **Build injection (`scripts/patch_android_widget.py`)** — flet's
  `[tool.flet.android.receiver]` pyproject support can't emit the
  `<meta-data android.appwidget.provider>` pointer a widget requires, so an
  idempotent CI step (both APK workflows, after the serious_python patch)
  copies the Java/res tree into the generated Android project and merges the
  receiver + config activity into the manifest. Java sources keep their own
  absolute package dir, so a fork with a different org still works.
- **In-app page (Tools → Home-screen widget)** — deploy / rotate-token /
  remove the endpoint via the run sheet, with the paste-ready URL + copy
  button; token + host persist in settings. Registered in the nav rail,
  Tools hub, and per-page help. Persian translations for all 22 new strings.
- 25 new tests (endpoint 18 incl. the awk-vs-Python score invariant; patch
  script 7 incl. idempotency + namespace-fork + resource cross-references).
  Full suite: 933 passed.

### Added — first slice of next-version-ideas.md (v1.8 quick wins)
- **Risk-tiered confirmation visual language (H3)** — the risk classifier
  already graded every command into safe / writes / destructive / dangerous,
  but the confirmation dialogs never *showed* the tier. New
  `ui.theme.risk_tier_style()` + `ui.components.common.risk_badge()` map each
  tier to a consistent semantic color + icon + label (green = read-only,
  amber = changes state, red = deletes data, deep-red = dangerous).
  `gate_risk` now passes the worst command's tier to `ask_yes_no` /
  `ask_typed`, so every risk-gated prompt displays the colored badge — the
  visual spine of the human-in-the-loop safety net.
- **Server tag filter (H8)** — `ConnectionProfile.tags` existed but couldn't
  be filtered on. New pure helpers `unique_tags()` / `filter_by_tag()` plus an
  in-place filter-chip bar on the Servers page ("All" + one chip per distinct
  tag). Tapping a chip filters the list live; a no-match state offers a
  "Clear filter" action. Matching is case-insensitive.
- **Smart empty states (H2)** — `empty_state()` gained a customizable
  `action_icon` (was hard-coded to ADD) and its `on_action` is now wired as a
  real click handler. The Servers "No servers yet" state now offers a direct
  "Add server" button; a tag filter with no matches offers "Clear filter".
- Persian translations added for the 5 new strings (`Changes state`,
  `Deletes data`, `No servers match this tag`, `Clear the filter to see all
  servers.`, `Clear filter`), with ZWNJ per W3C ALREQ.
- 19 new tests in `tests/test_v18_ideas.py` (full suite: 873 passed).

### Added — UI/UX follow-up (risk-spine polish + list control)
- **Risk-tiered dialog title + icon** — the confirmation dialog *header* now
  adopts the tier's color and a leading icon (green check / amber edit / red
  delete / deep-red warning), not just a badge in the body. New
  `ui.components.common.risk_title(title, level)`; `ask_yes_no` / `ask_typed`
  use it when a `risk_level` is supplied, so the whole dialog reads as the risk
  level at a glance.
- **Unified snippets risk visuals** — the Commands page had two *separate*
  risk→color maps (`_RISK_TO_STATE` colored destructive and dangerous
  *identically*; `RISK_COLORS` for the live text) that collided with the v1.8
  `risk_tier_style`. Both are removed: the row badge and the live-as-you-type
  preview in the snippet editor now use the shared `risk_tier_style` /
  `risk_badge`, so an `rm` is red and a `reboot` is deep-red everywhere —
  rows, live preview, and confirm dialog all match. The live preview also
  upgrades from a plain colored text line to the pill + explanation.
- **Servers sort control** — a sort dropdown (Name / Recent / Status) now
  sits beside the tag filter on the Servers page, with a pure
  `sort_profiles(profiles, mode)` helper. "Status" groups by health
  (seen<24h → stale → never) matching the tile's status pill. The
  filter+sort row hides when there's ≤1 server.
- Persian translations for the 3 sort labels, with ZWNJ.
- 13 new tests (full suite: 886 passed).

### Added — command palette UX (risk-aware hub)
The topbar search button already opened a palette, but it was a flat list with
no risk cues, no recent commands, no keyboard nav, and no way to learn the
risk color language. Upgraded into a true command palette:
- **Risk badges in the palette** — snippet + recent-command items now carry a
  `risk_level` and render the same `risk_badge` as the confirmation dialog, so
  a destructive command is visibly red *before* you run it from the palette.
  Closes the safety gap where the unified risk language didn't reach the hub.
  `services.palette.Item` gained a `risk_level` field.
- **Recent commands** — the last 12 commands from the activity log appear as
  "Repeat: <cmd>" entries; selecting one re-runs it through the existing
  risk-gated `run_snippet` path (gate + execution + logging all apply).
- **Risk-tier legend** — a "Risk tiers help" entry opens a dialog teaching the
  four tiers (green/amber/red/deep-red) with badge + description + example
  command each. The palette is now also the entry point to learning the color
  language, capping the risk-spine learnability story.
- **Section grouping** — results are grouped under translated headers (Pages /
  Servers / Commands / Recent / Services / Containers / Sites / Files / Help)
  instead of a flat list. New pure `group_of()` / `group_by()` helpers.
- **Keyboard navigation** — ↑/↓ move the selection, Enter activates, Esc
  closes. The page's previous `on_keyboard_event` (e.g. the terminal's) is
  saved and restored on close so palette keys never collide with page keys.
- Persian translations for the new section/kind labels + legend strings, ZWNJ.
- 16 new tests in `tests/test_palette_ux.py` (full suite: 902 passed).

### Added — UI/UX polish batch (risk-spine completion + glanceability + states)
A sustained pass extending the unified risk visual language to every surface
where a command appears, plus glanceability, accessibility, and consistent
loading/empty states across the 48-page app.

**Risk spine — now unified end-to-end** (same `risk_badge` everywhere):
- **Activity page** — `risk_badge` per log row (replacing an inconsistent bare
  8×8 dot) + a risk filter dropdown (All / Safe / Writes / Destructive /
  Dangerous) so you can find every destructive command ever run.
- **Fleet page** — `risk_badge` on each snippet-picker row + the live-run dialog
  header, so a destructive fleet run is visibly red before you start it.
- **Overview page** — a mini recent-activity feed (last 5 commands on this
  server) with a `risk_badge` per row; the dashboard now shows what was last
  run + how risky without opening Activity.
- **Terminal** — a "Risk check" toolbar button (shield icon) that classifies the
  shell command under the cursor + shows a `risk_badge` dialog. Gated to the
  shell prompt (skips vim/less/top via the alt-screen flag) so editor text
  isn't misclassified. The risk language now reaches the PTY itself.
- **Chat** — AI-suggested command blocks now use the unified `risk_badge`
  instead of a bare colored "DESTRUCTIVE" label; dropped the now-dead
  `RISK_COLORS` constant.

**Command palette + shortcuts:**
- **Ctrl/Cmd+K** opens the palette globally on non-terminal pages (the terminal
  keeps its PTY keyboard; the topbar search button works there). The search
  button tooltip advertises the shortcut.
- **F1** opens a keyboard-shortcuts reference dialog (also linked from the
  page-help dialog) documenting Ctrl+K, ↑/↓, Enter, Esc, Ctrl+↑/↓.

**Glanceability:**
- **Nav-rail fleet health dot** — a green/amber/red badge on the Servers nav
  item reflecting fleet health (any server never-connected → red, stale >24h →
  amber, else green), visible from any page. New pure `fleet_health()` helper
  + 6 tests.

**Accessibility — tooltip sweep:** added missing tooltips on icon-only buttons
across profiles, tunnels, envedit, chat (Send), dns/certificates (Refresh),
databases (pagination chevrons), editor (close-tab), files (clear-clipboard),
backups (Refresh).

**Personalization:**
- **Density control** in Settings → Appearance (compact / comfortable /
  spacious) wired to Flet's `VisualDensity`. Was hardcoded to COMPACT.

**Consistent states — `loading_row` + `empty_row` helpers** (compact
spinner+label / icon+text for list placeholders, parallel to the full-page
`loading_state`/`empty_state`): applied across activity, packages, network,
users (loading); dns, tunnels, transfers, alerts, k8s, diskusage, profiles,
backups, chat, proxy, packages, monitor (empty). Bare "Loading…"/"No X" text
is now a consistent iconned cue app-wide.

**Health page:** color the score rating by level (green/amber/red) + an
all-clear green-check card instead of an empty list.

Persian translations (ZWNJ) added for every new user-facing string. Full suite:
908 passed, 1 skipped (was 902).



### Fixed
- **Android `versionCode` now increases per build** — Myket (and Google Play /
  CafeBazaar) reject an upload whose integer `versionCode` is not strictly
  higher than the previous one. With no build number configured anywhere,
  Flutter defaulted `versionCode` to `1` on every build, so every upload after
  the first collided with it and Myket rejected "version not higher than
  before". Both APK workflows now pass `--build-number ${{ github.run_number }}`
  to `flet build apk`, which maps directly to Android `versionCode`; the
  workflow run number increases by 1 on every build, so each artifact's
  `versionCode` exceeds all prior uploads. (Signed APK verified: was
  `versionName 1.7.0 / versionCode 1`; next build → `versionCode 31`.)

## [Unreleased] — v5 feature wave

### New: Android widgets (native)
- **Interactive switches** (API 31+): Services widget rows and the Firewall
  UFW toggle are real RemoteViews compound buttons; the check state commits
  only after the command succeeds (two-tap armed like before).
- **"System" theme**: fifth widget theme resolved from the launcher's night
  mode at render time (falls back to dark pre-Android-12).
- **Predictive widgets**: CPU/RAM trend arrows (least-squares over the
  existing history ring buffers) + "disk full in ~Nd" extrapolation and a
  cert-expiry countdown line (Certs widget).
- **Quick-settings tile** (`FleetTileService`): fleet rollup in the shade —
  ACTIVE all-healthy / INACTIVE with counts; tap refreshes.
- **Widget undo**: destructive taps (restart, ufw toggle, kill-when-unit)
  offer a 30-second one-tap Undo row.

### New: app features
- **Scheduled digests** (#7): daily/weekly server report to the existing
  notifier channels, catch-up-on-wake scheduling, "Send now" button.
- **Traffic budgets** (#8): per-connection monthly quota (GB) with 80/95%
  warnings, overage-date projection, monitor-driven sampling, digest lines.
- **Config drift detection** (#9): one-SSH-pass fingerprint (sudoers, sshd -T,
  cron, listening ports, enabled units, security pkgs) + baseline store +
  "Check for changes" on the Profiles page with an accept-as-new-baseline flow.
- **Uptime accounting** (#10): JSONL probe history (fleet probe hook),
  30-day uptime % on fleet tiles and on the generated status page.
- **Editor undo/redo** (#16): per-tab stacks with burst coalescing.
- **Diff against backup** (#18): Files row menu → newest matching archive
  member extracted via `tar -xzOf`, unified-diff dialog.
- **Biometric app lock** (#23): `BiometricUnlockActivity` (platform
  confirm-credential dialog) + marker-file bridge; fingerprint button on
  the lock screen with PIN fallback. Desktop: unchanged PIN flow.
- **Compliance report** (#24): one-SSH-pass collector + standalone printable
  HTML (hardening statuses, certs, firewall, failed units, audit-chain
  verification) exported from the Hardening page.
- **Session recording** (#25): terminal commands (text only, never output)
  append into the tamper-evident activity chain.
- **First-run tour** (#26): four cards, once, skippable.
- **Living demo data** (#28): seeded random walk (per-minute deterministic)
  for monitor/sysinfo/log-tail values on the demo server.
- **Lock-screen search** (#29): "Unlock & search" opens the command palette
  immediately after PIN/biometric unlock.

### Already present (verified, not duplicated)
- Folder drag-and-drop upload (#15) and bulk selection in Files (#17) were
  already implemented in the current tree; per-page help texts (#27) exist
  in `ui/page_help.py` and render behind the topbar Help button.

### Tests
- New `tests/test_v5_features.py` (15 tests) covering digests, traffic
  budgets, drift, uptime history, compliance HTML, biometric marker logic,
  editor undo/redo and the Java `Trend` math on the JVM.
- JVM harness javac discovery updated for the sandbox JDK path; harness
  excludes Android-only sources added in this wave.
- Suite: **1013 passed** (970 at the start of this wave).

## [1.7.0] — 2026-12-02

### Added — 6 new tool categories
- **Hardening** — one-tap SSH/firewall/updates/rootkit actions (9-entry
  catalog) built on the service-installer framework.
- **Certificates** — list, renew, and issue Let's Encrypt certs via certbot,
  with expiry tracking (`days_left`, color-coded).
- **DNS records** — manager for Cloudflare, Porkbun, and DigitalOcean with
  encrypted provider credentials.
- **App Stacks** — multi-container compose stacks (Nextcloud+Postgres+Redis,
  Outline, n8n, Redmine, Ghost, Gitea).
- **Profiles** — capture a server's setup (instances + snippets) and replay it
  on a fresh server.
- **Onboarding** — guided 7-step secure-a-fresh-VPS checklist; each step links
  to the relevant tool.
- **Status page** — generate + deploy a responsive HTML status page to the
  server's web root.

### Added — 5 feature improvements
- **Outbound alert channels** (Telegram / Discord / ntfy / Pushover / webhook)
  in `services/notifiers.py`, with per-channel encrypted configs.
- **Off-server backup destinations** (S3 / Backblaze B2 / SFTP / rclone) in
  `services/backups.py`.
- **Per-instance HTTP health probe** in the installer wizard (web apps get an
  HTTP probe; databases don't).
- **Bulk instance operations** (restart-all / stop-all / update-all /
  backup-all) in the wizard.
- **Tools hub** — 40 tiles + dynamic per-instance tiles in a responsive grid.

### Added — CI/CD
- `web-build.yml` — Flet web bundle + multi-stage Docker image pushed to GHCR
  + opt-in VPS rsync deploy.
- `windows-build.yml` — native Windows `.exe` via `flet build windows` on a
  `windows-latest` runner, attached to GitHub Releases on `v*` tags.
- `android-apk-unsigned.yml` — keystore-secret-free fallback that always
  produces an APK artifact.
- `Dockerfile` + `docker/nginx.conf` + `.dockerignore` for the web image.

### Changed
- Centralized the app version as `APP_VERSION` in `ui/context.py` (single
  source of truth read by the Settings → About row) to prevent the version
  drift that shipped v1.7 showing v1.5.
- Persian translations added for every new v1.7 string (~50 entries).

### Tests
- 854 pass (11 new test files, +148 tests).

## [1.5.0] — 2026-11

### Added — 15 new features
**Connection & SSH**
- Per-server keep-alive tuning (`keepalive_interval` / `keepalive_count_max`).
- SOCKS4/5 proxy support (`services/socks_proxy.py`), per-connection.
- Per-connection PIN gate (`requires_pin`).
- 3-tier connection health badge (active / <24h / stale) + lock icon.

**Data export**
- Audit log export (full tamper-evident hash chain as JSON).
- Monitor metrics export (CSV time series + JSON snapshot).

**AI assistant**
- Saved prompts library (`storage/ai_prompts.py` + chat menu integration).
- AI quick-actions on list rows ("Ask AI about this" on Processes / Services /
  Logs).
- AI diff preview + Apply (fetch remote content, show unified diff, write via
  SFTP on Apply).

## [1.4.5] – [1.4.9] — 2026-11

### Added / Fixed
- v1.4.5 — Full Persian translation + modern UI refresh + bug fixes.
- v1.4.6 — Fix Myket buttons doing nothing (Flet 1.x UrlLauncher).
- v1.4.7 — Fix `FloatingActionButton` crash on wide screens.
- v1.4.8 — AI assistant promoted to a full page (was an overlay); Tools grid
  made responsive.
- v1.4.9 — Fix terminal backspace (deleted 2 chars instead of 1); TAKVPS brand
  theme introduced.

## [1.3.0] — 2026-11

### Added — Modern UI refresh
- Design tokens in `ui/theme.py` (spacing / radius / elevation / icon-size
  scales) — a single source of truth for the visual language.
- Semantic state colors (`state_color`, `status_to_state`) mapping arbitrary
  status strings to 7 semantic states with container/on/plain roles; pages no
  longer hard-code `ft.Colors.GREEN`.
- Modern `common.py` components: `card`, `status_pill`, `empty_state`,
  `loading_state`, `error_state`, `skeleton_list`, `section_header`,
  `page_header`, and a calmer `ConnectionBanner`.
- Density preset (compact default for high information density).

## [1.0.0] – [1.2.x] — 2026-10 to 2026-11

### Added — the foundation (phases 1–18)
The app reached feature-completeness through an incremental phased build:
- **Core:** SSH/SFTP transport (asyncssh), TOFU host keys, jump hosts, PTY
  shells, the `AppContext` central state, the `Shell` + `Dest` navigation,
  the `EventBus`.
- **Files / editor / terminal:** SFTP browser, multi-tab editor with syntax
  highlighting, VT100 terminal emulator.
- **Monitoring:** live CPU/RAM/disk/net charts, health score, disk-usage.
- **Server managers:** systemd services, cron, packages, Docker, Nginx,
  firewall, processes, network, users & SSH keys.
- **Service-installer framework:** game servers, self-hosted apps, mail,
  static sites — streaming install runsheets.
- **AI assistant:** streaming chat with tool-calling.
- **Security:** on-device encrypted vault (Fernet), tamper-evident activity
  log (SHA-256 hash chain), the risk classifier, redaction.
- **Misc:** snippets, fleet runner, backups, WireGuard, Kubernetes, databases,
  tunnels, the command palette.

> Detailed per-patch notes for v1.0.1–v1.2.x were not kept; this entry
> summarizes the trajectory. The phase milestones (phase 13, phase 14 parts
> 1–9 + final, phase 15 + terminal, phase 16, 17, 18) correspond to the
> incremental feature drops that became v1.0.0.

[Unreleased]: https://github.com/aliattack1/takvps/compare/v1.7.0...HEAD
[1.7.0]: https://github.com/aliattack1/takvps/releases/tag/v1.7.0
[1.5.0]: https://github.com/aliattack1/takvps/compare/v1.4.9...v1.5.0
[1.4.5]: https://github.com/aliattack1/takvps/compare/v1.3.0...v1.4.5
[1.3.0]: https://github.com/aliattack1/takvps/compare/v1.0.0...v1.3.0
[1.0.0]: https://github.com/aliattack1/takvps/releases/tag/v1.0.0
