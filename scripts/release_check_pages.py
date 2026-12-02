"""Final release check: import the shell + construct every v1.7 page.

Catches two classes of release-blocking bugs that py_compile / the unit
suite can miss:
  1. Import-time errors in a new page module (a symbol referenced at module
     scope that doesn't exist) — surfaced by `import ui.shell`, which pulls
     in every page module.
  2. Construction-time throws (a control built with a bad attribute, a typo
     in a field name, an unhandled None) — surfaced by calling each page
     function with a MagicMock ctx.
"""
from __future__ import annotations
import importlib
import sys
import traceback
from pathlib import Path
from unittest.mock import MagicMock

# Ensure the project root (parent of scripts/) is importable when this script
# is run directly, so `import ui.shell` resolves without a manual PYTHONPATH.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

PAGES = [
    ("ui.pages.hardening", "hardening_page"),
    ("ui.pages.certificates", "certificates_page"),
    ("ui.pages.dns", "dns_page"),
    ("ui.pages.stacks", "stacks_page"),
    ("ui.pages.profiles", "profiles_page"),
    ("ui.pages.onboarding", "onboarding_page"),
    ("ui.pages.statuspage", "statuspage_page"),
    ("ui.pages.alerts", "alerts_page"),       # v1.7 channels editor
    ("ui.pages.backups", "backups_page"),     # v1.7 off-server destinations
    ("ui.pages.settings", "settings_page"),   # hosts the v1.7 About row
]


def main() -> int:
    failures: list[str] = []

    # 1. Import the whole shell — pulls every page module + its top-level symbols.
    try:
        importlib.import_module("ui.shell")
        print("[OK] import ui.shell — all page modules resolved")
    except Exception as exc:  # noqa: BLE001
        failures.append(f"import ui.shell: {exc}")
        print(f"[FAIL] import ui.shell raised: {exc}")
        traceback.print_exc()

    # 2. Construct each page with a permissive MagicMock ctx.
    ctx = MagicMock(name="AppContext")
    # Pages commonly iterate these at construction; give them empty defaults
    # so MagicMock's auto-attribute (non-iterable) doesn't false-fail.
    ctx.settings.alert_channels = []
    ctx.settings.backup_destinations = []
    ctx.settings.dns_providers = []
    ctx.settings.onboarding_done = []
    ctx.page.controls = []
    ctx.page.overlay = MagicMock(controls=[], append=lambda *a, **k: None,
                                  clear=lambda *a, **k: None)

    for mod_name, fn_name in PAGES:
        try:
            mod = importlib.import_module(mod_name)
            fn = getattr(mod, fn_name)
            ctrl = fn(ctx)
            tag = f"{mod_name}.{fn_name}"
            if ctrl is None:
                failures.append(f"{tag}: returned None")
                print(f"[FAIL] {tag}: returned None")
            else:
                print(f"[OK]   {tag}: built {type(ctrl).__name__}")
        except Exception as exc:  # noqa: BLE001
            failures.append(f"{mod_name}.{fn_name}: {exc!r}")
            print(f"[FAIL] {mod_name}.{fn_name}: {exc!r}")
            traceback.print_exc()

    print()
    if failures:
        print(f"RESULT: {len(failures)} FAILURE(S)")
        for f in failures:
            print("  -", f)
        return 1
    print(f"RESULT: all {len(PAGES)} pages imported + constructed OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
