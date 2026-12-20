"""Regression tests for Flet API misuse that a normal import can't catch.

Background: the Servers page shipped broken for two weeks because
`ft.Dropdown(..., on_change=...)` was valid in Flet 0.28 but removed in
Flet 0.70+ (renamed to on_select) — and no test ever *constructed* the page,
so the TypeError only surfaced on a real device at startup
("Dropdown.__init__() got an unexpected keyword argument 'on_change'").

These tests:
  1. AST-scan every ui/ page for Dropdown constructions/assignments that use
     on_change (must be on_select in Flet >= 0.70).
  2. CONSTRUCT every page's view with a real flet + a mock context, so any
     bad control kwarg raises here instead of on the user's phone.
"""
from __future__ import annotations

import ast
import importlib
from pathlib import Path
from unittest.mock import MagicMock

import pytest

REPO = Path(__file__).resolve().parent.parent
UI = REPO / "ui"


# ---------------------------------------------------------------------------
# 1. Static AST scan: no Dropdown(on_change=...) anywhere under ui/
# ---------------------------------------------------------------------------
def _dropdown_on_change_violations() -> list[tuple[str, int]]:
    """(file, line) of every Dropdown built or assigned on_change."""
    bad = []
    for py in sorted(UI.rglob("*.py")):
        try:
            tree = ast.parse(py.read_text(encoding="utf-8"))
        except SyntaxError:
            continue  # other suites catch syntax errors
        for node in ast.walk(tree):
            # ft.Dropdown(..., on_change=...) constructor calls
            if isinstance(node, ast.Call):
                fn = node.func
                name = getattr(fn, "attr", getattr(fn, "id", ""))
                if name == "Dropdown" and any(
                        kw.arg == "on_change" for kw in node.keywords):
                    bad.append((str(py.relative_to(REPO)), node.lineno))
            # some_dd.on_change = ... attribute assignments
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for t in targets:
                    if (isinstance(t, ast.Attribute) and t.attr == "on_change"
                            and isinstance(t.value, ast.Name)
                            and "dd" in t.value.id.lower()):
                        bad.append((str(py.relative_to(REPO)), node.lineno))
    return bad


def test_no_dropdown_on_change_anywhere():
    """Flet >= 0.70 removed Dropdown.on_change (renamed on_select). Any
    occurrence crashes the page with a TypeError at construction time."""
    violations = _dropdown_on_change_violations()
    assert not violations, (
        "Dropdown with on_change found (use on_select): "
        + "; ".join(f"{f}:{l}" for f, l in violations)
    )


# ---------------------------------------------------------------------------
# 2b. Static scan: every ft.Icons.X / ft.Colors.X constant must exist
# ---------------------------------------------------------------------------
def test_all_icon_and_color_constants_exist():
    """The monitor page shipped a crash because ft.Icons.LIST_OFF doesn't
    exist in Flet 1.1.4 (AttributeError at render). Scan every constant
    referenced under ui/ + services/ so none can ship again."""
    try:
        import flet as ft
    except ImportError:
        pytest.skip("flet not installed")
    import re
    refs = set()
    for base in (UI, REPO / "services", REPO / "main.py"):
        paths = [base] if base.is_file() else base.rglob("*.py")
        for py in paths:
            refs.update(re.findall(r"ft\.(?:Icons|Colors)\.([A-Z0-9_]+)",
                                   py.read_text(encoding="utf-8")))
    bad = []
    for member in sorted(refs):
        for cls in ("Icons", "Colors"):
            if hasattr(getattr(ft, cls, None), member):
                break
        else:
            bad.append(member)
    assert not bad, f"non-existent ft.Icons/Colors constants: {bad}"


# ---------------------------------------------------------------------------
# 3. Runtime smoke: construct every page view with real flet
# ---------------------------------------------------------------------------
def _page_modules() -> list[str]:
    mods = []
    for py in sorted((UI / "pages").glob("*.py")):
        if py.stem.startswith("_") or py.stem == "widget":
            continue  # widget page needs a live SSH context (deploy buttons)
        mods.append(f"ui.pages.{py.stem}")
    return mods


@pytest.mark.parametrize("mod_name", _page_modules())
def test_page_constructs_without_crash(mod_name):
    """Every page's <stem>_page(ctx) must build with real flet controls —
    catches removed/renamed control kwargs (like Dropdown.on_change)."""
    try:
        import flet  # noqa: F401
    except ImportError:
        pytest.skip("flet not installed")
    mod = importlib.import_module(mod_name)
    fn_name = f"{mod_name.rsplit('.', 1)[-1]}_page"
    fn = getattr(mod, fn_name, None)
    if fn is None:
        pytest.skip(f"no {fn_name}() in {mod_name}")
    ctx = MagicMock()
    ctx.store.data.language = "en"
    ctx.store.data.nav_order = []
    # monitor's Thresholds read from settings as plain tuples.
    ctx.store.data.thr_cpu = (70, 90)
    ctx.store.data.thr_ram = (80, 92)
    ctx.store.data.thr_disk = (80, 92)
    # Real dataclasses for the objects pages actually read — a MagicMock
    # breaks numeric comparisons/indexing deep inside rendering code.
    from services.sysinfo import SysInfo
    from services.monitor import Snapshot, Metrics, Thresholds
    snap = Snapshot(mem_total_kb=1_048_576, mem_avail_kb=524_288,
                    load=(0.1, 0.2, 0.3), uptime_s=3600.0)
    info = SysInfo(hostname="vps", distro="Debian 12", kernel="6.1",
                   arch="x86_64", mem_total_kb=1_048_576, mem_avail_kb=524_288,
                   load=(0.1, 0.2, 0.3), uptime_s=3600.0, uid=1000,
                   sudo="none", package_manager="apt", has_systemd=True)
    ctx.sysinfo = info
    metrics = Metrics(
        cpu=5.0, cores=[5.0], mem_total_kb=1_048_576, mem_used_kb=524_288,
        mem_pct=50.0, swap_total_kb=0, swap_used_kb=0, swap_pct=0.0,
        load=(0.1, 0.2, 0.3), uptime_s=3600.0, users=1, procs=80,
        temp_c=None, mounts=[], net={}, net_down=0.0, net_up=0.0,
        disk_read=0.0, disk_write=0.0, top_cpu=[], top_mem=[],
        taken_at=1_700_000_000.0)
    ctx.monitor.last = metrics
    ctx.monitor.thresholds = Thresholds()
    # history is a dict of series lists (h["cpu"], h["ram"], …).
    ctx.monitor.history = {"cpu": [], "ram": [], "swap": [], "net": [],
                           "down": [], "up": []}
    ctx.monitor.series = lambda *a, **k: []
    # Most pages read these; MagicMock absorbs the rest.
    view = fn(ctx)
    assert view is not None


# ---------------------------------------------------------------------------
# 4. pyproject [tool.flet.android].proguard_rules: the widget SSH lifeline
# ---------------------------------------------------------------------------
def test_pyproject_has_widget_proguard_rules():
    """v2.2 regression guard: the Flutter Gradle plugin force-enables R8 on
    release builds and only keeps what proguard-rules.pro says (flet renders
    it from this key). JSch + eddsa load their crypto backends reflectively
    (Class.forName on names from the config table), so without -keep rules
    R8 strips com.jcraft.jsch.jce.*, bc.*, and all of net.i2p.crypto.eddsa
    → every widget dies with ClassNotFoundException jce.Random on release
    builds while debug builds (and the app's asyncssh) work fine.
    A cheap test here fails the CI test job in ~seconds instead of shipping
    a broken signed APK."""
    # tomllib is stdlib on 3.11+; the CI matrix also runs 3.10, where the
    # tomli backport is already a transitive dependency (pip/pytest land).
    try:
        import tomllib
    except ModuleNotFoundError:                                # pragma: no cover
        import tomli as tomllib
    doc = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))
    android = doc.get("tool", {}).get("flet", {}).get("android", {})
    rules = android.get("proguard_rules")
    assert isinstance(rules, list) and rules, "proguard_rules missing from [tool.flet.android]"
    # EXACT keep rules, not just "mentions the package": v2.2 shipped
    # `-keep,allowshrinking,allowobfuscation` which is WORSE than useless —
    # allowshrinking lets R8 remove the classes anyway (same as keepnames)
    # and allowobfuscation would rename them so JSch's
    # Class.forName("com.jcraft.jsch.jce.Random") lookup fails identically.
    # The CI dex from that build was byte-identical to the broken one.
    expected_keeps = {
        "-keep class com.jcraft.jsch.** { *; }",
        "-keep class net.i2p.crypto.eddsa.** { *; }",
        "-keep class dev.takvps.takvps.** { *; }",
    }
    for rule in rules:
        assert "allowshrinking" not in rule and "allowobfuscation" not in rule, \
            f"plain -keep required (no modifiers): {rule}"
    assert expected_keeps.issubset(set(rules)), \
        f"missing keep rules: {expected_keeps - set(rules)}; got {rules}"
    # -dontwarn for the optional deps kept-code references (JNA/Pageant,
    # BouncyCastle bc.* KEX, slf4j/log4j, jgss, junixsocket): without them
    # R8 aborts the release build with "Missing class com.sun.jna..." (v2.2.1).
    warns = {r for r in rules if r.startswith("-dontwarn")}
    for needed in ("com.sun.jna.**", "org.bouncycastle.**", "org.slf4j.**",
                   "org.ietf.jgss.**"):
        assert any(needed in w for w in warns), f"missing -dontwarn for {needed}"
