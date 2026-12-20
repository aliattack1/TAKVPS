<div align="center">

# TAKVPS

**Client-only SSH / VPS manager — manage Linux servers from your phone, desktop, or browser. No backend. Nothing installed on the server.**

[![Tests](https://img.shields.io/badge/tests-854%20passing-brightgreen)](#testing)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/)
[![Flet](https://img.shields.io/badge/Flet-1.1.x-41a0ff)](https://flet.dev)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](./LICENSE)
[![Version](https://img.shields.io/badge/version-1.7.0-6ef535)](./CHANGELOG.md)

[Features](#features) · [Install](#install) · [Build](#build-from-source) · [Deploy the web app](#deploy-the-web-app-to-a-vps) · [Docs](#documentation) · [Contributing](./CONTRIBUTING.md)

</div>

---

TAKVPS is a single-app VPS control panel that talks **directly** to your servers
over SSH from your device. There is no relay, no dashboard server, no agent to
install on the box — your credentials live encrypted on your device, and every
command runs over an SSH connection you control.

It ships as an **Android APK**, a **Windows app**, and a **web app** (Docker),
all built automatically by GitHub Actions.

> **Persian-first.** The UI defaults to فارسی (right-to-left) with full English
> support and live language switching. Persian typography follows W3C ALREQ
> guidance (ZWNJ in compound words, Persian punctuation, Western digits in
> technical contexts).

## Features

**Connect & navigate**
- SSH + SFTP via asyncssh, jump-host chaining, SOCKS4/5 proxy, per-connection
  PIN gate, 3-tier connection health badge, TOFU host-key verification.
- Responsive shell: desktop sidebar, phone bottom-bar + drawer, live RTL/LTR
  switch, user-rearrangeable navigation.

**Files, editor, terminal**
- SFTP file browser with permissions, recycle bin, folder transfer planning.
- Multi-tab code editor with syntax highlighting for 12+ languages.
- VT100/xterm terminal emulator with tmux sessions + scrollback search.

**Monitor & secure**
- Live CPU/RAM/disk/net charts, 0–100 health score, disk-usage cleanup.
- One-tap **hardening** catalog (SSH keys-only, default-deny firewall,
  fail2ban, autoupdates, rootkit checks).
- **Certificates** — list/renew/issue Let's Encrypt certs with expiry tracking.
- **DNS records** manager (Cloudflare / Porkbun / DigitalOcean).
- Firewall (ufw/firewalld), users & SSH keys, WireGuard, tunnels.

**Run things**
- Service-installer wizard: game servers, self-hosted apps (Nextcloud, n8n,
  Outline, Gitea…), mail server, static sites — streaming install runsheets.
- **App Stacks** — multi-container compose (Nextcloud+PG+Redis, Outline, n8n,
  Redmine, Ghost, Gitea).
- Docker / Nginx / Kubernetes / databases / cron / packages / processes / logs.
- **Profiles** — capture a server's setup and replay it on a fresh box.
- **Onboarding** — guided secure-a-fresh-VPS checklist.

**Automate**
- **Outbound alert channels** — Telegram, Discord, ntfy, Pushover, webhook.
- **Off-server backup destinations** — S3, Backblaze B2, SFTP, rclone.
- **Status page** — generate + deploy a responsive HTML status page.
- **Android home-screen widgets (19 kinds)** — arm64-v8a APK (~65 MB) — every tool category at a
  glance, fully client-side (SSH straight from the phone, nothing installed
  on the server): metrics in 4 sizes (bars, one-line, donut rings, and a
  4×3 with a live CPU/RAM sparkline), Docker (2 sizes), one-tap commands,
  game servers, firewall, status pill, fleet health (all servers on one
  tile), health score, package updates, certificate expiry, top processes
  (tap twice to kill), network + optional ping, failed systemd units (tap
  twice to restart), a live log-file tail, and a server clock with NTP
  state. Each widget is personally themeable (4 themes, 6 accents,
  compact mode) with its own refresh interval (down to 15 s) and shows
  "updated Ns ago" so a stalled tile is visibly stale.
- Fleet runner — run a command across all saved servers in parallel.
- Tamper-evident activity log (SHA-256 hash chain).

**AI assistant**
- Streaming chat (OpenAI / Anthropic / Gemini / Ollama), tool-calling, saved
  prompts, per-server context, "Ask AI about this" on any list row, diff
  preview + apply. Every AI-proposed command passes through the risk
  classifier before it can run.

**Safety**
- A hand-written **risk classifier** grades every command (safe / writes /
  destructive / dangerous) and routes the worst one to typed, yes/no, or no
  confirmation — the human-in-the-loop spine for both the AI assistant and
  the fleet runner.

## Install

Pre-built artifacts are produced by CI on every push to `main` and on version
tags. Download them from the **Actions** tab → the latest run → Artifacts, or
from the **Releases** page on a `v*` tag.

| Platform | Artifact | How to use |
|---|---|---|
| Android | `takvps-release-apk` (signed) or `takvps-unsigned-apk` (fallback) | Sideload the `.apk`. The signed build needs the project's keystore secrets; the unsigned build always produces an APK. |
| Windows | `takvps-windows` | Unzip + run `takvps.exe`. |
| Web | `ghcr.io/<owner>/takvps-web:latest` (Docker image) | `docker run -d -p 80:80 ghcr.io/aliattack1/takvps-web:latest` |

> ⚠️ **Web build limitation:** browsers cannot open raw TCP sockets, so the
> app's SSH features do not work in the web build. The web build is intended
> for read-only / config / bundle-management use. Use the Android or Windows
> build for real SSH. See [docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md).

## Build from source

Requires Python 3.10+ and the Flet CLI.

```bash
git clone https://github.com/aliattack1/takvps.git
cd takvps
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install flet-cli

# Run the desktop app directly (dev)
flet run main.py

# Build a platform package
flet build apk       # Android APK
flet build windows   # Windows .exe (on Windows)
flet build web       # static web bundle in build/web/
```

Build secrets (for the signed Android APK) and the VPS deploy secrets (for the
web rsync job) are documented in [docs/DEVELOPMENT.md](./docs/DEVELOPMENT.md).

## Deploy the web app to a VPS

**Option A — Docker (easiest):** once CI pushes the image to GHCR,
```bash
docker run -d --name takvps-web -p 80:80 --restart unless-stopped \
  ghcr.io/aliattack1/takvps-web:latest
```

**Option B — static files behind your own nginx:** set repo variable
`ENABLE_VPS_DEPLOY=true` and the secrets `VPS_HOST`, `VPS_USER`, `VPS_SSH_KEY`,
`VPS_WEB_ROOT`. The `web-build.yml` workflow rsyncs the static bundle to
`$VPS_WEB_ROOT/` and reloads nginx on every push to `main`.

The Dockerfile is a multi-stage build (Python builder runs `flet build web`,
nginx:alpine serves the result) — see [Dockerfile](./Dockerfile) and
[docker/nginx.conf](./docker/nginx.conf).

## Testing

```bash
pip install -r requirements.txt   # includes pytest
python -m pytest                  # 854 tests, ~3s
```

Tests cover the pure-logic services (parsers, command builders, the risk
classifier, i18n, the audit chain, the vault, the app bundle, notifiers, DNS,
certificates, stacks, profiles) and the headlessly-constructible UI. See
[docs/DEVELOPMENT.md](./docs/DEVELOPMENT.md) for the test layout.

## Documentation

| Document | What it covers |
|---|---|
| [CHANGELOG.md](./CHANGELOG.md) | Version history, release by release. |
| [docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md) | Project structure, the boot flow, how the layers fit together, the key abstractions. |
| [docs/DEVELOPMENT.md](./docs/DEVELOPMENT.md) | How to read the code, set up a dev env, run tests, and add a new feature. |
| [CONTRIBUTING.md](./CONTRIBUTING.md) | How to contribute, coding conventions, the PR process. |
| [SECURITY.md](./SECURITY.md) | Threat model + how to report a vulnerability. |
| [docs/WORKFLOWS_IDEAS.md](./docs/WORKFLOWS_IDEAS.md) | CI/CD roadmap (unified release workflow, version-sync guard, lint, i18n check, security scans). |
| [docs/PHASE14_IDEAS.md](./docs/PHASE14_IDEAS.md) | Feature roadmap. |

## Tech stack

- **Flet** (Flutter-for-Python) — UI.
- **asyncssh** — SSH/SFTP transport, jump hosts, PTY shells.
- **httpx** — outbound alert channels, DNS providers, AI streaming.
- **cryptography** (Fernet + scrypt) — on-device secret vault + bundle encryption.
- **flet-charts** — real `LineChart`s in the Monitor (optional; falls back to
  bar sparklines in packaged builds — see
  [docs/WORKFLOWS_IDEAS.md](./docs/WORKFLOWS_IDEAS.md)).

## Project structure (brief)

```
main.py            # entry point: wires SettingsStore → AppContext → Shell
core/              # foundations: errors, EventBus, models, SSHClient, tunnels, fmt
ui/                # presentation: Shell, AppContext, theme, pages/, components/
services/          # ~70 domain modules (pure logic) + services/ai/
storage/           # JSON/JSONL stores + the encrypted Vault
assets/            # app icon + splash
tests/             # pytest suite (854 tests)
.github/workflows/ # tests, signed/unsigned APK, web+Docker, Windows
Dockerfile         # multi-stage web image
docker/nginx.conf  # SPA-aware nginx config
docs/              # ARCHITECTURE, DEVELOPMENT, roadmaps
```

See [docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md) for the full map.

## Contributing

Pull requests are welcome. Please read [CONTRIBUTING.md](./CONTRIBUTING.md)
first — it covers the coding conventions (the `_t()` translation helper, the
`AppContext` pattern, the pure-service / thin-page split, the `Dest`
navigation), the test expectations, and the PR checklist.

By contributing, you agree that your contributions will be licensed under the
[MIT License](./LICENSE).

## License

[MIT](./LICENSE) © 2026 aliattack1

## Acknowledgements

- [Flet](https://flet.dev) — Flutter for Python.
- [asyncssh](https://asyncssh.readthedocs.io/) — async SSH/SFTP.
- The Persian typography guidance follows the W3C [Arabic Layout Requirements](https://www.w3.org/TR/alreq/) note.
