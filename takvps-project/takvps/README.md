# TAKVPS
**v1.2.0** — Client-only SSH/VPS manager (Flet + asyncssh). No backend; nothing installed on servers.

Manage your Linux servers from your phone or desktop. Connect via SSH, browse files, run commands,
monitor resources, manage Docker/Nginx/WireGuard/Kubernetes, chat with an AI assistant, and more —
all from one app, with nothing installed on the server.

## What's new in v1.2.0 — Persian/RTL UI

This release adds comprehensive Persian (Farsi) language support and right-to-left layout:

- **Page-level RTL** — when the user's language is `fa`, the entire layout flips to right-to-left
  (navigation rail moves to the right, padding/margins mirror, text right-aligns). This follows
  the W3C [Arabic & Persian Layout Requirements](https://w3c.github.io/alreq/) and the
  [Material 3 bidirectionality](https://m3.material.io/foundations/layout/bidirectionality-rtl)
  guidance.
- **Vazirmatn font** — the de-facto standard Persian UI font
  ([github.com/rastikerdar/vazirmatn](https://github.com/rastikerdar/vazirmatn)) is loaded from
  the jsDelivr CDN when Persian is active. Falls back to the platform's default sans-serif
  (Noto Sans Arabic on Linux, Tahoma on Windows, Geeza Pro on macOS) if the CDN isn't reachable.
- **2,425 Persian translation entries** (up from 151 in v1.0) covering navigation, file manager,
  firewall, networking, WireGuard, AI chat, terminal, settings, overview, and the first-run tour.
- **Persian help text** for every page — the topbar "?" button now opens a Persian explanation
  for users with language=fa.
- **Smart digit handling** — ordinal UI counts ("3 servers" → «۳ سرور») use Persian-Indic
  digits (U+06F0..U+06F9), while technical values (ports like `:22`, IPs like `10.0.0.1`,
  versions like `v1.2.3`, percentages like `75%`) stay in Western form. This matches Behdad
  Esfahbod's note that "in Iran people read and write western digits in a Latin context".
- **Half-space (ZWNJ, U+200C)** is used in all Persian compound words like «فایل‌ها», «می‌خواهم»
  per the Persian script convention.
- **Persian punctuation** — ، ؛ ؟ « » (Persian comma, semicolon, question mark, guillemets)
  used throughout the translation dictionary.
- **RTL icon mirroring** — directional icons (back/forward arrows, chevrons, first/last-page)
  swap automatically in RTL. Symmetric icons (refresh, search, settings, shield) stay as-is.
  Charts and progress bars stay LTR per Material 3 — only the linear progress fill direction
  mirrors.
- **Rail text bump** — Persian glyphs need slightly more vertical space than Latin (dots/marks
  above and below the baseline), so the rail label size was bumped from 10→11 and the rail width
  from 80→100 to give Persian labels like «پراکسی معکوس» room to render without ellipsis.
- **20 new regression tests** in `tests/test_persian_ui.py` covering translation coverage, digit
  conversion, technical-value detection, icon mirroring, RTL flag, and Persian help text.

## Features

- **SSH terminal** — full VT100/xterm emulator with wide-char (CJK/emoji) support, mouse reporting,
  function keys (F1-F12), command history, search-in-scrollback, copy/select, and tmux session persistence.
- **File manager** — SFTP browsing, drag-and-drop uploads (desktop), folder download/upload, recycle bin,
  bookmarks, transfer queue with progress bars, and auto-refresh after uploads.
- **Code editor** — multi-tab editing with syntax highlighting (12+ languages), find/replace, save with
  permission preservation, and optional backup before overwrite.
- **Monitoring** — live CPU/RAM/disk/network stats with real line charts, per-core CPU, top processes,
  health score, and configurable thresholds.
- **AI assistant** — bring-your-own-key (OpenAI, Anthropic, Gemini, local Ollama/LM Studio). Native
  tool-calling, per-server system prompts, conversation branching, and command risk classification.
- **Server managers** — Docker, Nginx, Caddy/Traefik, systemd services, cron, packages, firewall,
  processes, network, users & SSH keys, databases, WireGuard VPN, Kubernetes.
- **Fleet operations** — run commands across all saved servers in parallel with live progress.
- **Security** — encrypted credential vault, audit log with tamper-evidence, app lock (PIN), and
  per-server AI safety constraints.
- **Backup & restore** — encrypted full-app-state export bundle for easy migration.
- **Persian/RTL UI** (v1.2) — full right-to-left layout, Vazirmatn font, 2,425 Persian translations,
  smart Persian/Western digit handling, and Persian help for every page.

## Run (desktop)
    pip install -r requirements.txt
    flet run main.py

## Test
    pytest

## Build
    flet build apk        # Android (arm64-v8a)
    flet build windows    # Windows
    flet build linux      # Linux
    flet build macos      # macOS

`cryptography` (asyncssh's only native dependency) is resolved from pypi.flet.dev.

## CI
GitHub Actions workflows in `.github/workflows/`:
- `tests.yml` — runs pytest on every push/PR (Python 3.10, 3.11, 3.12).
- `release.yml` — on a `v*` tag push, builds Android APK + Windows .exe + Linux tar.gz + macOS .app
  and creates a GitHub Release with all artifacts attached.
