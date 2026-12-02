# Contributing to TAKVPS

Thanks for your interest in contributing! TAKVPS is a client-only SSH/VPS
manager — every command runs over an SSH connection from the user's device, so
correctness and safety matter more than feature count. This document explains
how to set up a dev environment, the coding conventions every contribution is
expected to follow, and the pull-request process.

> First time here? Read [docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md) for the
> big picture and [docs/DEVELOPMENT.md](./docs/DEVELOPMENT.md) for the
> "how to read the code" path before you start.

## Quick start

```bash
git clone https://github.com/aliattack1/takvps.git
cd takvps
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt          # flet, asyncssh, httpx, cryptography, flet-charts, pytest
pip install flet-cli                      # the build/run CLI

flet run main.py                          # launch the desktop app (dev)
python -m pytest                          # 854 tests, ~3s
```

Python 3.10+ is required (3.11 recommended). The CI matrix runs 3.10 / 3.11 /
3.12.

## How to propose a change

1. **Open an issue first** for anything beyond a typo or small bug fix —
   describe the problem and the approach you have in mind. This avoids
   duplicate work and design dead-ends.
2. **Branch from `main`**: `git checkout -b feat/<short-description>` or
   `fix/<...>`.
3. **Write code + tests** following the conventions below.
4. **Run the full suite**: `python -m pytest` must pass. If you added a new
   service module, add a `tests/test_<module>.py` covering its pure functions.
5. **Update docs** if your change is user-facing: add a `CHANGELOG.md` entry
   under `[Unreleased]`, and update `docs/` if the architecture shifted.
6. **Open a pull request** using the PR template. Reference the issue
   (`Closes #123`).

## Coding conventions

### 1. Pure services, thin pages

This is the most important convention. The `services/` layer is **pure logic**:
no Flet, no asyncssh imports. A service module exposes `cmd_*` / `build_*` /
`parse_*` functions that take and return plain data. The `ui/pages/` layer is
**thin**: it calls `await ctx.ssh.run(svc.some_cmd(...))` then
`svc.parse_*(r.stdout)` and renders the result.

```python
# services/example.py  — pure, unit-testable
def list_widgets_cmd() -> str: ...
def parse_widgets(stdout: str) -> list[Widget]: ...
```
```python
# ui/pages/example.py  — thin
r = await ctx.ssh.run(svc.list_widgets_cmd())
widgets = svc.parse_widgets(r.stdout)
```

For network services (alert channels, DNS providers), split into
`build_request(...)` (pure → testable) and `send(request)` (one httpx call).
See `services/notifiers.py` and `services/dns.py` for the pattern.

### 2. The `AppContext` pattern

One `AppContext` instance (`ui/context.py`) holds the entire app state —
storage, the SSH client, controllers, all the stores, and the hooks the Shell
sets. Every page receives it as `ctx`. Don't reach for global state; if you
need something, it's on `ctx` (or should be added there).

`APP_VERSION` lives at the top of `ui/context.py` — bump it **and**
`version` in `pyproject.toml` together when cutting a release.

### 3. Translation: `_t()` everywhere

The app defaults to Persian (`fa`) with English fallback. Every user-facing
string goes through the translation helper:

```python
lang = ctx.store.data.language
_t = lambda s: translate(s, lang)          # noqa: E731
ft.Text(_t("My label"))
```

Then add the Persian entry to `TRANSLATIONS` in `services/i18n.py`:
```python
"My label": "برچسب من",
```

Technical values (ports, IPs, versions, percentages) stay in Western digits —
`smart_digits(text, lang)` handles this; don't transliterate them. Directional
icons go through `mirror_icon(name, lang)` so they flip for RTL.

### 4. Adding a new tool page

1. Create `services/<tool>.py` with pure `cmd_*` / `parse_*` (or a `CATALOG` of
   `CatalogEntry`s if it's an installer — reuse `services/service_installer.py`
   + `services/runner.py`).
2. Create `ui/pages/<tool>.py` exposing `<tool>_page(ctx) -> ft.Control`
   (delegate to `ui/components/installer_wizard.wizard_page` if installer-shaped).
3. Register a `Dest(...)` in `ui/shell.py:_destinations()`; add the key to
   `LIVE_KEYS` if it should rebuild on connection events, and `FAB_KEYS` if it
   should show the Ask-AI button.
4. Add a `(key, label, icon, desc)` tile to `ui/pages/tools.py:TOOLS`.
5. Add Persian entries for every `_t(...)` string you introduced.
6. Add `tests/test_<tool>.py` covering the pure functions with fixture strings.

### 5. Colors and spacing come from `ui/theme.py`

Never hard-code `ft.Colors.GREEN` / hex values. Use
`state_color(state, role)` / `status_to_state(status)` for semantic colors, and
the `SPACE` / `RADIUS` / `ELEVATION_*` / `ICON_SIZE` tokens for layout. This
keeps the seven theme presets working.

### 6. Safety: every command is risk-classified

Both the AI assistant and the fleet runner route every command through
`ctx.gate_risk(title, commands)` → `services.risk.classify`. If you add a new
command-execution path, gate it the same way. The classifier is conservative:
unknown commands default to `writes`. If you add a new high-risk verb, extend
the relevant `_HANDLERS` entry in `services/risk.py` + add a test.

### 7. Secrets

- Never log or display raw secrets. `services/redact.py:redact(text)` strips
  private keys, API tokens, `user:pass@` URLs, `KEY=value` patterns — use it
  before showing command output.
- On-device secrets live in the encrypted `Vault` (`storage/vault.py`). Outbound
  configs (alert channels, DNS providers, backup destinations) store sensitive
  fields with the `"enc:"` prefix via `encrypt_config` / `decrypt_config`.
- Never commit `.env`, keystores, or keys — they're in `.gitignore`.

## Testing

- Tests live in `tests/`, named `test_<area>.py`. Two conventions coexist:
  phase-based (`test_phase2.py` … `test_phase18.py`) and feature-based
  (`test_ai.py`, `test_dns.py`, …).
- Prefer **feature-based** names for new tests.
- Test the pure functions with fixture strings (parse output, build commands,
  classify risk). The UI is tested only where it's constructable headlessly
  (design tokens, `state_color`, page-build error catching).
- Run `python -m pytest` before pushing. CI runs the same suite on
  Python 3.10 / 3.11 / 3.12.

## Commit messages

Use a short subject prefixed with the area, then a body for anything
non-obvious:

```
certificates: parse expiry from certbot --list-certs output

certbot emits "  Certificate Name: x" (some versions prefix a dash);
the parser now strips both. Adds test_parse_certs_handles_dashed_names.
```

Keep history readable — avoid commit messages that are just a UUID or "wip".

## Pull request checklist

- [ ] `python -m pytest` passes (no new failures).
- [ ] New pure functions have tests with fixture inputs.
- [ ] Every new user-facing string has a Persian translation in `i18n.py`.
- [ ] No hard-coded colors/sizes — uses `ui/theme.py` tokens.
- [ ] No new command-execution path bypasses `gate_risk`.
- [ ] No secrets / `.env` / build artifacts committed.
- [ ] `CHANGELOG.md` has an `[Unreleased]` entry for user-facing changes.
- [ ] `APP_VERSION` (ui/context.py) and `version` (pyproject.toml) agree, if
      you bumped them.

## Branch protection + CI

`main` is the release branch. The CI workflows (`.github/workflows/`) run
tests, build the signed + unsigned APKs, the web bundle + Docker image, and the
Windows app on every push and pull request. Make sure the **tests** job is
green before requesting review.

## License

By contributing, you agree that your contributions will be licensed under the
[MIT License](./LICENSE).
