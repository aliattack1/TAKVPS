# TAKVPS v1.6.0 — Service Installer Framework

This release adds a shared **Service Installer framework** and four tools built on top of it. Each tool lets you browse a catalog, see hardware requirements + a description before install, install with live streaming output, and manage the running instance — all from the Tools hub. When you install something, a dynamic tile appears in Tools named after that instance.

## What's new

### Shared framework (`services/service_installer.py`)
A generic catalog + installer + instance manager that all four tools use:
- `CatalogEntry`: id, name, description (short + long), hardware reqs (RAM/disk/CPU), ports + purpose, license, install method, install steps (list of `Step`), lifecycle commands (start/stop/status/logs), config files, notes.
- `Instance`: a per-server installation of a catalog entry, persisted to `~/.takvps/service_instances.json`.
- `InstanceStore`: per-tool + per-connection filtering so each server only sees its own instances.
- Helpers: `open_ports_cmd` (ufw, SSH always re-allowed first), `systemd_unit`, `docker_run_cmd` (idempotent — removes old container first), `download_cmd` (curl + tar/unzip), `parse_status`, `substitute` (lifecycle command templating).
- `ui/components/installer_wizard.py`: reusable catalog browser + detail dialog + install sheet (uses the existing `run_in_sheet` for live output) + instance manager.

### 1. Game Server Manager (`game_servers`)
28 open-source / free-to-host game servers. **No SteamCMD-only games** (Valheim, Palworld, Rust, ARK, CS2, ... are intentionally excluded). Each entry shows RAM/disk/CPU, ports, license, and a full description before install.

Catalog by genre:
- **Tower defense / factory**: Mindustry, Factorio (headless)
- **Sandbox / voxel**: Minecraft (PaperMC), Minetest/Luanti, Veloren
- **2D sandbox / adventure**: Terraria (standalone dedicated server)
- **RTS**: OpenTTD, OpenRA (Red Alert/Dune 2000), Warzone 2100, Zero-K, Widelands
- **Turn-based**: Battle for Wesnoth, Freeciv-web, TripleA
- **2D platformer**: DDNet, Teeworlds
- **Arena FPS**: Xonotic, OpenArena, Red Eclipse, AssaultCube, Cube 2: Sauerbraten, Unvanquished, ioquake3 (Quake III), OpenSpades
- **Artillery**: Hedgewars
- **Racing**: SuperTuxKart
- **Action RPG**: Flare
- **Roguelike**: NetHack (dgamelaunch)

Install methods: apt (distro-packaged), binary download + systemd unit, Java jar + systemd, Docker.

### 2. Self-Hosted App Installer (`selfhosted`)
**82 apps** across every category a server commonly hosts. All Docker-based (the Docker manager installs Docker if it's missing). Each entry has hardware requirements + description.

Categories covered:
- Cloud storage: Nextcloud, ownCloud, Seafile, Syncthing
- Media servers: Jellyfin, Emby, Navidrome, Funkwhale
- Photos: Immich, PhotoPrism, Lychee
- Wikis/notes: Outline, BookStack, Wiki.js, HedgeDoc, Joplin Server
- Documents: Paperless-ngx, Stirling-PDF
- RSS: Miniflux, FreshRSS, RSSHub
- Blog/CMS: Ghost, WriteFreely
- Federation: Mastodon, Pixelfed, GoToSocial, Lemmy
- Password managers: Vaultwarden
- DNS/ad blocking: Pi-hole, AdGuard Home, Technitium DNS
- Automation: n8n, Node-RED, Activepieces
- Monitoring: Uptime Kuma, Glances, Changedetection.io
- Analytics: Plausible, Umami, Matomo
- Chat: Mattermost, Rocket.Chat, Matrix Synapse, Zulip
- Code/git: Gitea, Forgejo, Woodpecker CI
- Project management: Plane, Vikunja, Wekan, Planka
- CRM/ERP: Odoo, ERPNext, Mautic
- Office: Collabora, OnlyOffice, Etherpad
- Drawing: Excalidraw, draw.io
- Dashboards: Dashy, Homarr
- Database/low-code: Adminer, Metabase, NocoDB, Appsmith
- Object storage: MinIO
- Notifications: ntfy, Gotify
- Books/comics: Calibre-Web, Komga
- AI: Ollama, Open-WebUI, Stable Diffusion WebUI (Forge)
- Home automation: Home Assistant
- Web server: Caddy
- Helpdesk: Zammad
- Container management: Portainer, Dockge
- Utilities: FileBrowser, code-server, Shlink, Watchtower

### 3. Mail Server Installer (`mail`)
6 mail server stacks with **auto port management** — every install opens the standard mail ports (25, 80, 443, 110, 143, 465, 587, 993, 995) via ufw, with SSH always re-allowed first so a bad rule can't lock the user out.

Stacks:
- **Mailcow** (Dockerized) — the de-facto full suite (Postfix, Dovecot, SOGo, Rspamd, ClamAV, ACME, web admin)
- **Mailu** — lighter Docker alternative
- **Stalwart** — modern all-in-one Rust server (SMTP/IMAP/JMAP/Sieve)
- **Maddy** — composable Go all-in-one, tiny footprint
- **Postfix + Dovecot + Rspamd** — classic apt install, no Docker
- **Postal** — outbound-only high-volume sender (Mailgun alternative)

Also includes `dns_records_for()` which generates the exact MX, SPF, DKIM, DMARC, autoconfig, and autodiscover DNS records the user must publish at their registrar.

### 4. Static Site Deployer (`static_sites`)
Connect a git repo → pick a generator → deploy to Caddy (auto-HTTPS) or nginx. The deploy pipeline: clone → build → stage to `/var/www/<site>` → write web-server block → reload.

11 generators supported: Hugo, Jekyll, Astro, 11ty, Gatsby, Vite (Vue/React SPA), VuePress, Docusaurus, MkDocs, Next.js (static export), Zola.

## Files added
- `services/service_installer.py` — shared framework
- `services/game_servers.py` — 28-entry game catalog
- `services/selfhosted.py` — 82-entry app catalog
- `services/mail_server.py` — 6 mail stacks + DNS record generator
- `services/static_sites.py` — 11 generators + deploy pipeline
- `ui/components/installer_wizard.py` — shared catalog browser + installer UI
- `ui/pages/game_servers.py`, `selfhosted.py`, `mail.py`, `static_sites.py` — page wrappers
- `tests/test_service_installer.py` — 29 tests (catalog integrity, command helpers, deploy pipeline, DNS records)

## Files changed
- `ui/shell.py` — registered the four new pages in nav + LIVE_KEYS + FAB_KEYS
- `ui/pages/tools.py` — added four catalog tiles + dynamic instance tiles
- `ui/page_help.py` — help text for the four new pages (EN + FA)
- `pyproject.toml` — version 1.5.0 → 1.6.0

## Tests
701 passed, 1 skipped (up from 672 — added 29 new tests for the framework + catalogs).
