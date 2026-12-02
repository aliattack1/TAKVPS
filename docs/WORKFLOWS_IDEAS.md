# GitHub Actions / workflows — ideas & roadmap

Status of the CI/CD setup as of v1.7:

| Workflow | Trigger | What it does |
| --- | --- | --- |
| `tests.yml` | push / PR | Runs the pytest suite (854 tests). |
| `android-apk.yml` | push / PR / dispatch | Signed release APK (needs keystore secrets). |
| `android-apk-unsigned.yml` | push / PR / dispatch | Unsigned release APK fallback (no secrets). |
| `web-build.yml` | push / PR / tag / dispatch | Flet web bundle artifact + nginx Docker image to GHCR + optional VPS rsync. |
| `windows-build.yml` | push / PR / tag / dispatch | Native Windows `.exe` zip + release attach on tags. |

Below are the **additional workflows worth adding** to make releases reliable
and the project maintainable. Ordered roughly by value-to-effort ratio.

---

## 1. Unified release workflow (`release.yml`) — **highest priority**

Right now each build workflow has its own tag/release handling, and there's no
single "cut a release" action. Add a `release.yml` triggered on tag `v*` that:

1. Re-runs `tests.yml` as a required gate.
2. Fans out to the four build jobs (signed APK, unsigned APK, web, windows) —
   either by reusing their artifacts or by calling them with `workflow_call`.
3. Creates **one** GitHub Release named after the tag, with **all** artifacts
   attached (`takvps-release-apk`, `takvps-unsigned-apk`, `takvps-web.zip`,
   `takvps-windows.zip`, `takvps-web` Docker image link).
4. Generates the changelog from commits since the last tag (`gh api` or
   `mikepenz/release-changelog-builder-action`).
5. Bumps `APP_VERSION` in `ui/context.py` + `version` in `pyproject.toml` to
   match the tag (a pre-tag check could **fail the workflow if they don't
   match**, killing the "shipped v1.7 showing v1.5" class of bug for good).

This makes `git tag v1.7.1 && git push --tags` the entire release process.

## 2. Version-sync guard (`version-check` job, or part of `tests.yml`)

A cheap, fast job that asserts `APP_VERSION` (ui/context.py),
`pyproject.toml`'s `version`, and (if on a tag) `github.ref_name` all agree.
Fail the pipeline if they diverge. This is the direct guard against the
v1.5/v1.7 drift that just happened. ~20 lines of Python.

## 3. Lint + type-check (`lint.yml`)

Add `ruff check` (or `flake8`) + `mypy ui/ services/ storage/ core/` on every
push / PR. Runs in ~10 s, catches undefined names / unused imports / type
mismatches *before* the slow Flet builds waste CI minutes. Make it a required
check on PRs to `main`.

## 4. Translation completeness (`i18n-check.yml`)

A small script that, for every `_t("...")` key found in `ui/` + `services/`,
checks that a Persian (`fa`) entry exists in `services/i18n.py:TRANSLATIONS`.
Reports missing keys. This would have flagged the v1.7 strings that shipped
English-only for Persian users until the follow-up commit. Can be a pytest
test (lives in `tests/test_i18n_completeness.py`) so it runs inside
`tests.yml` for free.

## 5. Dependency updates (Dependabot or `update-deps.yml`)

Weekly PR bumping `flet`, `flet-cli`, `asyncssh`, `httpx`, `cryptography`,
`flet-charts`. Dependabot config (`.github/dependabot.yml`) is the lowest
effort — pip ecosystem, weekly, grouped into one PR. Catches security
advisories in `cryptography` / `asyncssh` automatically.

## 6. Security scanning

- **CodeQL** (`github/codeql-action`) — semantic analysis of the Python
  source on push + PR + weekly. Free for public repos.
- **Trivy** scan of the `takvps-web` Docker image in `web-build.yml` after
  the push step — fail the job on `HIGH`/`CRITICAL` CVEs in the nginx base.
- **`pip-audit`** against `requirements.txt` in `tests.yml` — flags known
  vulnerable Python packages.

## 7. Web smoke test (`web-smoke.yml` or a job in `web-build.yml`)

After `flet build web`, serve `build/web` with a static server
(`python -m http.server` in the background) + load it in a headless
Playwright browser, asserting the page renders (no white-screen), the
`<title>` is set, and no `Exception` appears in the console. Catches
"build succeeded but the app crashes on load" — which a zip artifact alone
can't. The `statuspage-sample.png` render in `scripts/` is a template for
this.

## 8. Stale issues / PRs (`.github/stale.yml`)

The `actions/stale` bot marks issues/PRs with no activity for 60 days + closes
them after another 14. Keeps the issue tracker scannable. Config-only, no
workflow file.

## 9. CI cache + artifact cleanup (`cleanup.yml`, scheduled)

A weekly cron job that prunes old workflow artifacts (`actions/delete-artifact`)
+ old Docker image tags from GHCR (via `gh api`). The four build workflows
each retain artifacts 30 days × every push; on an active repo this fills the
GitHub Packages + Actions storage quota fast.

## 10. Branch protection (settings, not a workflow)

On the `main` branch, require these as **mandatory** checks before merge:
`tests`, `lint`, `i18n-check` (once added), and at least `build-web` (the
fastest of the Flet builds). Require linear history + signed commits if the
team is small. This is configured in Settings → Branches, not a YAML file,
but it's what makes all the above workflows actually gate merges.

---

## Open question worth deciding

- **`flet-charts` in `pyproject.toml`?** It's in `requirements.txt` but not in
  `[project.dependencies`, so every `flet build` (APK, web, windows) ships
  *without* real `LineChart`s — the Monitor silently falls back to bar
  sparklines. Adding `flet-charts>=0.2` to `pyproject.toml` would restore the
  real charts in packaged builds, but it should be verified first that
  `flet-charts` packages cleanly under Pyodide (web build) before flipping it
  on everywhere.
