# TAKVPS — Feature Ideas for v1.5

A brainstormed roadmap for the next version, grouped by area. Each idea has a
priority (P1 = ship first, P2 = strong candidate, P3 = nice-to-have) and a
one-line rationale so it's easy to triage.

---

## 1. AI Assistant

The chat is now a full page (v1.4.8). The next leap is making the AI proactive
rather than only on-demand.

- **P1 — Conversational quick-actions from any page.** Long-press a row in
  Logs/Processes/Services → "Ask AI about this" prefills the chat with the
  row's context. Today this only exists in the terminal; extend it everywhere.
- **P1 — Saved AI prompts library.** Let users save and pin prompts like
  "Audit my firewall" or "Find what's eating disk" so they don't retype them.
  Store alongside snippets, with a `#ai` tag.
- **P2 — Streaming diff preview.** When the AI proposes a config change
  (nginx, systemd, .env), show a side-by-side diff and a one-tap "Apply"
  that writes the file via SFTP — no copy-paste into the editor.
- **P2 — AI-generated command explanations.** In the terminal, select a
  command → "Explain" → AI breaks down what each flag/pipe does, tuned to
  the connected server's OS (detected from context).
- **P3 — Multi-server AI context.** Let the AI reason across the whole fleet
  ("which of my servers is closest to its disk threshold?") by pulling a
  compact summary from each saved server in parallel.
- **P3 — Local-model cost guard.** When `ai_prefer_local` is on and no local
  model is reachable, warn before falling back to a paid API key.

## 2. Monitoring & Alerting

- **P1 — Home-screen widget (Android).** A 2×2 widget showing the active
  server's CPU/RAM/disk sparklines, updated on the existing poll interval.
  Tapping opens the app straight to Monitor.
- **P1 — Alert escalation rules.** Today alerts fire on a single threshold
  crossing. Add "fire after N consecutive checks above threshold" to cut
  flapping on bursty workloads.
- **P2 — Custom metric scripts.** Let users register a shell one-liner whose
  numeric output becomes a chart series on Monitor (e.g.
  `redis-cli llen jobs` → a queue-depth graph).
- **P2 — Export metrics as CSV/JSON.** One-tap export of the current monitor
  window for pasting into a ticket or spreadsheet.
- **P3 — Anomaly hints.** AI flags "RAM grew 40% in 10 min — investigate?"
  inline on the Monitor page when a derivative spikes.

## 3. Terminal & Editor

- **P1 — Snippet variables / templates.** Snippets today are plain strings.
  Add `{{port}}`, `{{user}}` placeholders that prompt for values on run, so
  one snippet like `ufw allow {{port}}/tcp` is reusable.
- **P2 — Split-pane terminal.** Two side-by-side sessions on wide screens /
  tablets, each with its own PTY — the ops classic.
- **P2 — Editor multi-tab.** The editor is single-file today. Tabs for a
  working set (nginx site + upstream + .env) would speed up config work.
- **P3 — Terminal themes.** Ship a few terminal color palettes (Dracula,
  Solarized, Tokyo Night) that match the app presets, independent of the
  UI theme.
- **P3 — Persistent session restore on crash.** If the app crashes while a
  tmux-less session is open, offer to reattach to the last cwd on next
  launch (best-effort, via shell history).

## 4. File Management

- **P1 — Batch transfer queue.** Select multiple files → "Download" enqueues
  them with a progress bar and retry-on-failure, instead of one-tap-per-file.
- **P2 — Folder sync (mirror).** One-direction mirror of a local folder to
  (or from) the server, with size + mtime diff preview — a lightweight
  alternative to `rsync` for users who can't install it locally.
- **P2 — In-app file diff.** Compare a remote file against a local file or
  another remote file side-by-side. (The config-diff dialog already does
  two servers; generalize it to local-vs-remote.)
- **P3 — File permissions editor.** A chmod dialog with checkboxes for
  r/w/x per owner/group/other, plus a numeric preview (755).

## 5. Fleet & Multi-Server

- **P1 — Fleet command broadcast.** Run a snippet or ad-hoc command across
  N selected servers at once, with results shown in a per-server table.
  Today each server must be touched individually.
- **P2 — Fleet health matrix.** A single grid (servers × checks) showing
  green/amber/red for disk, RAM, load, key services — sortable, so the
  worst server is always on top.
- **P3 — Tag / group servers.** Let users tag servers (web, db, staging)
  and filter the fleet + broadcast by tag.

## 6. Security & Access

- **P1 — SSH key generation in-app.** Generate an ed25519 keypair on-device,
  show the public key for copying to the server, and offer to install it via
  the existing authorized_keys editor. Removes the need for a desktop to
  create keys.
- **P2 — Per-connection 2FA gate (app-level).** Optional PIN/biometric
  re-prompt before connecting to servers tagged "production".
- **P2 — Known-hosts change alerts.** When a server's host key changes,
  block the connection and show a clear warning (today's behavior is
  best-effort; make it a hard stop with a "I accept" button).
- **P3 — Session audit log export.** A signed (HMAC) export of everything
  the app ran against a server, for compliance — timestamped command +
  output digest.

## 7. UX & Polish

- **P1 — Onboarding tour for the AI page.** A 3-step first-run hint on the
  new chat page: how to pick a profile, how to share context, how to apply a
  suggested command. Cuts the "what do I type?" friction.
- **P1 — Pull-to-refresh on list pages.** Services, packages, containers —
  add pull-to-refresh so muscle memory works.
- **P2 — Command palette everywhere.** The search palette exists today;
  surface it via a persistent "⌘K / magnifier" affordance on every page,
  not just the topbar.
- **P2 — Undo for destructive actions.** "Delete file", "stop service",
  "kill process" get a 5-second undo toast (stashing the pre-state).
- **P3 — Persian RTL audit pass.** A dedicated sweep to fix any remaining
  LTR-aligned controls (icons before labels, etc.) now that fa is the
  default language.

## 8. Connectivity & Reliability

- **P1 — Auto-reconnect with backoff.** When an SSH session drops mid-task,
  reconnect transparently (exponential backoff, max 3 tries) and resume the
  terminal session if tmux is attached.
- **P2 — Keep-alive tuning per server.** Expose ServerKeepAlive / interval
  settings per connection so flaky mobile networks don't drop idle sessions.
- **P2 — Connection health badge.** A persistent dot on each server card
  (green = connected, amber = reconnecting, red = down) updated in the
  background, not only when the page is open.
- **P3 — SOCKS proxy support.** Let users route SSH through a SOCKS proxy
  for networks that block direct 22.

---

## Suggested v1.5 scope (the "P1" set)

If only the P1 items ship, v1.5 would be a noticeable upgrade:

1. AI quick-actions from any page + saved prompts library
2. Android home-screen widget + alert escalation rules
3. Snippet variables/templates + batch file transfer queue
4. Fleet command broadcast
5. In-app SSH key generation
6. Onboarding tour for AI + pull-to-refresh on list pages
7. Auto-reconnect with backoff

That's a coherent "smarter + more reliable" release. The P2/P3 items become
v1.6 candidates.
