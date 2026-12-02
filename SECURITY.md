# Security Policy

TAKVPS is a **client-only** SSH/VPS manager: it connects directly from your
device to your servers over SSH. There is no backend, no relay, and nothing is
installed on the server. This document explains the security model and how to
report a vulnerability.

## Threat model

| Asset | Where it lives | How it's protected |
|---|---|---|
| SSH credentials (passwords, private keys, passphrases) | On-device encrypted vault (`~/.takvps/vault.json` + `vault.key`) | Fernet (AES-128-CBC + HMAC-SHA256). One random 256-bit master key. In `device` mode the key is in an owner-only file; in `passphrase` mode it's wrapped with a scrypt-derived KEK (N=2¹⁵) and the key file is removed. |
| Outbound channel / DNS provider / backup destination configs | In `settings.json`, sensitive fields encrypted | `"enc:"`-prefixed Fernet tokens via `encrypt_config` / `decrypt_config`; non-secret fields (URLs, priorities) stored in the clear. |
| Encrypted config bundle (export/import) | A single blob the user transfers | scrypt (N=2¹⁵) + Fernet off the UI thread; plaintext secrets never touch disk. |
| Host keys | `settings.json` `known_hosts` | TOFU (trust-on-first-use). A changed host key raises a loud red warning (`HostKeyChanged`) before connecting. |
| Activity log | `~/.takvps/activity.jsonl` | SHA-256 **hash chain** (`prev_hash` + `hash` per record). Editing a record in place breaks the chain and `ActivityLog.verify()` reports it. This is **tamper-evident, not tamper-proof** — an attacker with write access to the file can rewrite the whole thing. |
| Command execution | Over the user's SSH connection | Every command from the AI assistant and the fleet runner passes through `ctx.gate_risk()` → `services.risk.classify` before it can run. Destructive/dangerous commands require a typed or yes/no confirmation. |
| Command output (logs, display) | In memory + the activity log | `services/redact.redact(text)` strips private keys, API tokens, `user:pass@` URLs, and `KEY=value` patterns before anything is shown or logged. |

## What TAKVPS does *not* do

- It does **not** phone home. There is no telemetry, no analytics, no
  crash-reporting endpoint. The only outbound network the app makes is to the
  user's servers (SSH), to the AI provider the user configured (streaming
  chat), and to the alert/DNS/backup destinations the user configured.
- It does **not** store credentials in the clear, even temporarily. The vault
  is decrypted in memory only for the duration of a connection.
- It does **not** execute commands the AI suggests without the risk gate.

## Known limitations

- **Web build:** browsers cannot open raw TCP sockets, so the app's SSH
  features do not work in the web build. The web build is intended for
  read-only / config / bundle-management use. Use the Android or Windows build
  for real SSH. (Tracked in [docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md).)
- **`flet-charts` packaging gap:** `flet-charts` is in `requirements.txt` but
  not in `pyproject.toml`, so packaged builds (APK/web/windows) ship without
  real `LineChart`s — the Monitor falls back to bar sparklines. (Tracked in
  [docs/WORKFLOWS_IDEAS.md](./docs/WORKFLOWS_IDEAS.md).)

## Reporting a vulnerability

**Please do not open a public GitHub issue for security vulnerabilities.**

Instead, report them privately:

1. Go to the repo's **Security** tab → **Report a vulnerability** (GitHub's
   private vulnerability reporting), **or**
2. Send a private GitHub message to **aliattack1**.

Please include:
- A description of the issue and its impact.
- Steps to reproduce (a minimal example, if possible).
- The version (`APP_VERSION` in Settings → About, or `git rev-parse HEAD`).
- Any suggested fix.

You should receive an acknowledgement within **72 hours**. Please do not
disclose the issue publicly until a fix has been released.

## Scope

In scope: anything in the TAKVPS codebase in this repository — the SSH/SFTP
transport (`core/ssh_client.py`), the vault + bundle encryption
(`storage/vault.py`, `services/app_bundle.py`), the risk classifier
(`services/risk.py`), the redaction layer (`services/redact.py`), and the
authentication/host-key handling.

Out of scope: vulnerabilities in dependencies (Flet, asyncssh, httpx,
cryptography) — report those upstream. VPS servers themselves (the app does
not touch the server's security posture beyond what the user explicitly runs).

## Supported versions

Security fixes are applied to the latest `main` + the most recent release tag.
Older versions are not maintained.

| Version | Supported |
|---|---|
| 1.7.x | ✅ |
| < 1.7 | ❌ |
