<!-- Thanks for the PR! Fill in the sections below. Delete anything that doesn't apply. -->

## Summary

<!-- What does this change do, and why? Reference the issue if there is one: "Closes #123". -->

## What changed

<!-- Bullet list of the user-facing + internal changes. -->

-

## Type of change

- [ ] Bug fix (non-breaking)
- [ ] New feature (non-breaking)
- [ ] New tool page (added a Dest + Tools tile)
- [ ] New installer-framework catalog entry
- [ ] New outbound integration (alert channel / backup destination / DNS provider)
- [ ] Refactor / chore
- [ ] Breaking change

## Checklist

- [ ] `python -m pytest` passes (no new failures).
- [ ] New pure functions have tests with fixture inputs.
- [ ] Every new user-facing string has a Persian translation in `services/i18n.py`.
- [ ] No hard-coded colors/sizes — uses `ui/theme.py` tokens (`state_color`, `SPACE`, `RADIUS`, …).
- [ ] No new command-execution path bypasses `ctx.gate_risk` (the risk classifier).
- [ ] No secrets / `.env` / build artifacts committed.
- [ ] `CHANGELOG.md` has an `[Unreleased]` entry (for user-facing changes).
- [ ] `APP_VERSION` (`ui/context.py`) and `version` (`pyproject.toml`) agree — if I bumped one, I bumped both.
- [ ] Docs updated (ARCHITECTURE.md / DEVELOPMENT.md) if the architecture shifted.

## Notes for the reviewer

<!-- Anything non-obvious, any trade-offs, anything you want eyes on specifically. -->
