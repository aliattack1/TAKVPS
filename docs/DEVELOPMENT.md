# Development guide

How to set up a dev environment, read the codebase, run the tests, and add a
feature. For the architectural big-picture, read
[ARCHITECTURE.md](./ARCHITECTURE.md) first.

## Dev environment

```bash
git clone https://github.com/aliattack1/takvps.git
cd takvps
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt          # flet, asyncssh, httpx, cryptography, flet-charts, pytest
pip install flet-cli                      # the build/run CLI
```

Python 3.10+ (3.11 recommended). CI runs 3.10 / 3.11 / 3.12.

### Run the app (desktop, dev)

```bash
flet run main.py
```

This launches the desktop app against your local Python (not a packaged
build). Your data lives under `~/.takvps/` (or `$FLET_APP_STORAGE_DATA`).

### Run the tests

```bash
python -m pytest                  # full suite, ~3s
python -m pytest tests/test_dns.py -v      # one area
python -m pytest -k certificates             # by keyword
```

### Lint / syntax check (what CI does first)

```bash
python -m compileall -q core ui services storage main.py   # syntax gate
# (a ruff/flakey/mypy step is on the roadmap — see docs/WORKFLOWS_IDEAS.md)
```

## How to read the code

Read in this order — each step builds on the last:

1. **`main.py`** — the boot flow (settings → context → shell → first screen).
   ~150 lines, no surprises.
2. **`ui/context.py`** (`AppContext`) — the whole state graph. This is the file
   to keep open while reading anything else; every page receives `ctx` and
   reads from it. Note `APP_VERSION`, the connection lifecycle (`connect`/
   `disconnect`/`reconnect`/`test`), the sudo helpers (`get_sudo`/
   `run_privileged`/`write_privileged`), `gate_risk`, and the dialog methods.
3. **`ui/shell.py`** (`Shell`, `Dest`, `LIVE_KEYS`) — navigation + render.
   Understand `Dest` (one per page), `select_key` → `render()`, the wide-vs-
   phone split, and `_sync_poller` (why the monitor only polls while visible).
4. **Pick one page** in `ui/pages/` and read its **service counterpart** in
   `services/`. Good first pairs:
   - `ui/pages/packages.py` + `services/packages.py` (pure command builder +
     parser; classic pattern).
   - `ui/pages/dns.py` + `services/dns.py` (the `build_request` → `send`
     network split).
   - `ui/pages/hardening.py` + `services/hardening.py` + the
     `ui/components/installer_wizard.py` it delegates to (installer-framework
     pattern).
5. **`core/ssh_client.py`** + **`core/errors.py`** + **`core/events.py`** — the
   transport layer. `SSHClient` is the only thing that touches asyncssh
   directly; `translate(exc)` normalizes every failure into a `TakError`.
6. **`services/i18n.py`** (just the functions at the bottom — `translate`,
   `smart_digits`, `mirror_icon`) + **`ui/theme.py`** — the i18n/theme
   contract every page depends on.
7. **`storage/vault.py`** + **`storage/settings.py`** — the persistence +
   encryption layer.

### Three patterns that explain ~80% of the codebase

**Pattern A — pure service, thin page.** `services/<x>.py` exposes pure
`cmd_*`/`parse_*` (no Flet, no asyncssh). `ui/pages/<x>.py` calls
`await ctx.ssh.run(svc.cmd_*(...))` then `svc.parse_*(r.stdout)` and renders.
This is why the suite is fast: the pure functions are tested with fixture
strings, no SSH needed.

**Pattern B — `AppContext` carries everything.** State isn't scattered; it's
on `ctx`. The Shell sets hooks on `ctx` (`navigate`, `refresh_ui`,
`page_hooks`…); pages read `ctx.store.data`, `ctx.ssh`, `ctx.active`,
`ctx.vault`. If you need new state, add it to `AppContext` or to
`SettingsStore`, not a module global.

**Pattern C — `Dest` + `tools.py:TOOLS`.** A page is reachable iff it has a
`Dest` entry in `Shell._destinations()`. It's discoverable from the Tools hub
iff it has a tile in `tools.py:TOOLS`.

## How to add a feature

### Scenario 1 — a new server-manager tool (pure commands + a page)

**Goal:** e.g. "manage Redis instances."

1. **Write the service** — `services/redis.py`:
   ```python
   def list_cmd() -> str: ...
   def parse_instances(stdout: str) -> list[Instance]: ...
   def restart_cmd(name: str) -> str: ...
   ```
   No Flet, no asyncssh. Pure functions.
2. **Write the page** — `ui/pages/redis.py`:
   ```python
   def redis_page(ctx: AppContext) -> ft.Control:
       lang = ctx.store.data.language
       _t = lambda s: translate(s, lang)
       # ... call ctx.ssh.run(svc.list_cmd()) in a refreshable, render results
   ```
   Use the `ui/components/common.py` widgets (`card`, `status_pill`,
   `empty_state`, `page_header`) + `ui/theme.py` tokens. Run commands through
   `ctx.run_privileged` / `ctx.gate_risk`.
3. **Register the Dest** — in `ui/shell.py:_destinations()`, add:
   ```python
   "redis": Dest("redis", _t("Redis"), I.MEMORY, lambda: redis_page(c)),
   ```
   Add `"redis"` to `LIVE_KEYS` if it should rebuild on connection events.
4. **Add a Tools-hub tile** — append to `ui/pages/tools.py:TOOLS`:
   ```python
   ("redis", "Redis", I.MEMORY, "List and restart Redis instances.")
   ```
5. **Add Persian translations** for every `_t(...)` string in
   `services/i18n.py:TRANSLATIONS`.
6. **Write tests** — `tests/test_redis.py` with `parse_instances` fixtures
   (sample `redis-cli` output). Run `python -m pytest`.
7. **Changelog** — add an `[Unreleased]` / Added entry in `CHANGELOG.md`.

### Scenario 2 — an installer-framework tool (catalog + wizard)

For things that *install* software (a new self-hosted app, a new game server,
a new stack), reuse the framework instead of writing a page from scratch.

1. **Define a catalog** in a new `services/<x>.py`:
   ```python
   CATALOG: list[CatalogEntry] = [CatalogEntry(id="foo", name="Foo",
       description="...", config_fields=[...], files=[...],
       steps=[Step(...)], http_probe="/")]
   def by_id(id): ...
   def categories(): ...
   ```
   See `services/selfhosted.py` / `services/game_servers.py` / `services/stacks.py`
   for the shape. `Step`s are command templates using `{path}`/`{name}`/`{port}`
   placeholders filled by `services/service_installer.substitute`.
2. **Add the tool key** to `services/service_installer.py:TOOLS` (if it should
   be discoverable via the instance-tile mechanism).
3. **Write a thin page** (`ui/pages/<x>.py`) that delegates to
   `ui/components/installer_wizard.wizard_page(ctx, tool_key, catalog_lookup)`.
   Most installer pages are ~500 bytes — see `ui/pages/mail.py` (569 B) or
   `ui/pages/hardening.py` (569 B).
4. **Register the Dest + Tools tile + Persian strings + tests** as in
   Scenario 1.

### Scenario 3 — an outbound integration (alert channel / backup destination / DNS provider)

These follow the `build_request` → `send` split so the request construction is
unit-testable.

1. Add a `ChannelSpec`/`DestSpec`/`ProviderSpec` in `services/notifiers.py` /
   `services/backups.py` / `services/dns.py`.
2. Extend `build_request(...)` to handle the new kind (pure → testable).
3. Store sensitive fields encrypted (`encrypt_config`/`decrypt_config` with
   the `ENC_PREFIX="enc:"` pattern) in `SettingsStore`.
4. Add the UI editor row in the relevant page (`alerts.py` / `backups.py` /
   `dns.py`).
5. Test `build_request` + `validate_*` with fixtures.

### Scenario 4 — a new i18n string

```python
# in a page:
ft.Text(_t("Enable memory cgroup"))
# in services/i18n.py TRANSLATIONS:
"Enable memory cgroup": "فعال‌سازی cgroup حافظه",
```

Use `smart_digits(text, lang)` (not `to_persian_digits`) when the text may
contain technical values — it keeps ports/IPs/versions Western. Use
`mirror_icon(name, lang)` for directional icons so they flip for RTL.

### Scenario 5 — a new command path (e.g. a custom bulk action)

Anything that executes a command on the server must go through
`ctx.gate_risk(title, [commands])` → it classifies + routes to the right
confirmation dialog. **Never** call `ctx.ssh.run(...)` with a destructive
command without gating. If the command uses a verb the classifier doesn't know
(e.g. a new tool), extend `services/risk.py:_HANDLERS` + add a test.

## Coding conventions (summary)

- **Pure services, thin pages** — no Flet/asyncssh in `services/`.
- **`_t()` for every user-facing string** + a Persian translation entry.
- **`ui/theme.py` tokens for color/spacing** — never hard-code
  `ft.Colors.GREEN` or magic px.
- **`ctx` is the state** — no module globals; add to `AppContext` or
  `SettingsStore`.
- **`gate_risk` before any command** — the safety spine.
- **`redact(text)` before showing/logging** command output that may contain
  secrets.
- **Atomic writes** via `storage/fsutil.atomic_write(path, text, private=...)`.
- **Don't bump `APP_VERSION`/`pyproject.toml version` mid-feature** — leave it
  for the release commit, and bump both together.

See [CONTRIBUTING.md](../CONTRIBUTING.md) for the full conventions + PR
checklist.

## Testing

- **Location:** `tests/`, `test_<area>.py`.
- **Two naming conventions coexist:** phase-based (`test_phase2.py` …
  `test_phase18.py`, mapping to the old release roadmap) and feature-based
  (`test_ai.py`, `test_dns.py`, …). **Use feature-based names for new tests.**
- **What to test:** the pure functions in `services/` — parsers, command
  builders, the risk classifier, i18n, the audit chain, the vault, the app
  bundle, notifiers, DNS, certificates, stacks, profiles — with fixture
  strings. The UI is tested only where it's constructable headlessly (design
  tokens, `state_color`, page-build error catching).
- **Run:** `python -m pytest` from the repo root (so relative imports
  resolve). CI runs the same.

### A minimal test

```python
# tests/test_redis.py
import unittest
from services.redis import parse_instances

class ParseInstancesTests(unittest.TestCase):
    def test_parses_one_running(self):
        out = "redis:6379:1\nfoo\n"
        self.assertEqual([i.name for i in parse_instances(out)], ["redis:6379"])

    def test_empty_output_returns_empty(self):
        self.assertEqual(parse_instances(""), [])
```

## Build + release

### Local builds

```bash
flet build apk        # Android APK → build/apk/
flet build windows    # Windows .exe (on Windows) → build/windows/
flet build web        # static web bundle → build/web/
```

The signed Android APK needs a keystore; CI handles this. Locally, build the
unsigned APK or the web/windows builds.

### CI

Five workflows run on push/PR (see [ARCHITECTURE.md](./ARCHITECTURE.md) §
"Build + release"). The signed-APK + VPS-deploy jobs need secrets:

| Secret | Used by | Purpose |
|---|---|---|
| `KEYSTORE_BASE64` | `android-apk.yml` | The signing keystore, base64-encoded. |
| `KEYSTORE_PASSWORD`, `KEY_PASSWORD`, `KEY_ALIAS` | `android-apk.yml` | Keystore/key credentials. |
| `VPS_HOST`, `VPS_USER`, `VPS_SSH_KEY`, `VPS_WEB_ROOT` | `web-build.yml` | The VPS the web bundle is rsynced to (only when `vars.ENABLE_VPS_DEPLOY=true`). |

The web Docker image push to GHCR needs no extra secret — it uses the
auto-provided `GITHUB_TOKEN`.

### Cutting a release

1. Make sure `APP_VERSION` (`ui/context.py`) == `version` (`pyproject.toml`).
   (A version-sync CI guard is the #2 roadmap item in
   [WORKFLOWS_IDEAS.md](./WORKFLOWS_IDEAS.md).)
2. Update `CHANGELOG.md` — move `[Unreleased]` entries under a new
   `[1.7.1]` heading + date.
3. Commit + push to `main`.
4. Tag: `git tag v1.7.1 && git push --tags`. This triggers the `web-build.yml`
   + `windows-build.yml` tag jobs (Docker image tagged `:v1.7.1`, Windows zip
   attached to the Release).
5. The signed + unsigned APKs build on the push to `main` (not on tags).
6. Create the GitHub Release from the tag; attach the signed APK artifact.

A unified `release.yml` that does all of this from a single tag is the #1
roadmap item in [WORKFLOWS_IDEAS.md](./WORKFLOWS_IDEAS.md).

## Debugging tips

- **A page fails to load:** the Shell wraps page builds in try/except and shows
  a "This page failed to load" card — the real traceback is in the terminal
  where you ran `flet run`. Run `python scripts/release_check_pages.py` to
  construct every page with a mock ctx + see which one throws.
- **A command didn't run:** check `ctx.gate_risk` didn't veto it, and that
  `ctx.active` is set (you're connected). The risk classifier is conservative
  — unknown commands default to `writes` and need confirmation.
- **A string shows in English for Persian users:** you forgot the
  `TRANSLATIONS` entry, or the `_t()` call. (An i18n-completeness test is on
  the roadmap — see [WORKFLOWS_IDEAS.md](./WORKFLOWS_IDEAS.md).)
- **A packaged build (APK/web/windows) is missing a feature:** check whether
  the feature depends on `flet-charts` (in `requirements.txt` but not
  `pyproject.toml`) — packaged builds ship without it. See
  [WORKFLOWS_IDEAS.md](./WORKFLOWS_IDEAS.md).
- **Web build SSH features don't work:** expected — browsers can't open raw
  TCP sockets. Use the Android or Windows build for SSH.
