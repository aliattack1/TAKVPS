"""Render check: every v1.7 page builds its Flet control tree without raising.

The wizard (937 lines) is regression-tested for the 4 original tools in
test_service_installer.py; this confirms it also renders for the two new
installer-pattern tools (hardening, stacks), and that the five new
manager pages (certificates, dns, profiles, onboarding, statuspage)
construct cleanly.
"""
from __future__ import annotations

import flet as ft
import pytest

from services import hardening, stacks
from ui.components.installer_wizard import InstallerWizard


class _StubStatus:
    value = "connected"


class _StubSSH:
    status = _StubStatus()
    home = "/root"


class _StubActive:
    id = "conn-test"
    name = "test-server"


class _StubStoreData:
    language = "en"
    alert_services = []
    onboarding_done = []
    dns_providers = []
    backup_destinations = []
    alert_channels = []


class _StubStore:
    data = _StubStoreData()
    def save(self): pass


class _StubPage:
    def __init__(self):
        self.dialogs = []
        self._w = 400
    def update(self): pass
    def show_dialog(self, d): self.dialogs.append(d)
    def pop_dialog(self):
        if self.dialogs: self.dialogs.pop()
    def run_task(self, fn, *a, **k): pass
    @property
    def width(self): return self._w


class _StubCtx:
    def __init__(self):
        self.store = _StubStore()
        self.active = _StubActive()
        self.ssh = _StubSSH()
        self.page = _StubPage()
        self.vault = None
        self.navigate = lambda k: None
        self.refresh_ui = lambda: None
        self.refresh_sysinfo = lambda: None
    async def safe_run(self, cmd, timeout=30, sudo=False, input_text=None):
        from core.ssh_client import RunResult
        return RunResult(stdout="active", stderr="", exit_code=0)
    async def run_privileged(self, cmd, timeout=60, input_text=None, log_as=None):
        from core.ssh_client import RunResult
        return RunResult(stdout="ok", stderr="", exit_code=0)
    async def safe_confirm(self, title, detail=""): return False
    async def ask_yes_no(self, title, body, yes="Yes"): return False
    async def ask_typed(self, title, body, word): return False
    async def ask_text(self, title, label, password=False, ok="OK", value=""): return ""
    async def open_url(self, url): pass


def _count_tiles(ctrl):
    if isinstance(ctrl, ft.Container) and getattr(ctrl, "on_click", None):
        return 1
    n = 0
    children = getattr(ctrl, "controls", None) or getattr(ctrl, "content", None)
    if isinstance(children, list):
        for ch in children:
            n += _count_tiles(ch)
    elif children is not None:
        n += _count_tiles(children)
    return n


@pytest.mark.parametrize("tool_id,title,catalog,module,icon", [
    ("hardening", "Hardening", hardening.CATALOG, hardening, ft.Icons.SHIELD),
    ("stacks", "App Stacks", stacks.CATALOG, stacks, ft.Icons.VIEW_MODULE),
])
def test_wizard_renders_for_new_installer_tools(tool_id, title, catalog, module, icon):
    ctx = _StubCtx()
    w = InstallerWizard(ctx, tool_id, title, catalog, module, icon=icon)
    w.store._items.clear(); w.store.save()
    w.render()
    assert len(w.body.controls) > 0
    tile_count = sum(_count_tiles(c) for c in w.body.controls)
    assert tile_count == len(catalog), f"{tool_id}: {tile_count} tiles vs {len(catalog)} entries"


def test_hardening_wizard_instance_section_shows_when_installed():
    """An applied hardening action shows as an instance card with bulk ops."""
    from services.service_installer import Instance, InstanceStore, new_instance_id
    ctx = _StubCtx()
    w = InstallerWizard(ctx, "hardening", "Hardening", hardening.CATALOG, hardening, icon=ft.Icons.SHIELD)
    inst = Instance(id=new_instance_id("fail2ban"), catalog_id="fail2ban", tool="hardening",
                    name="fail2ban", install_path="/opt/takvps-hardening/fail2ban",
                    ports=[], connection_id="conn-test")
    store = InstanceStore(path=__import__("pathlib").Path("/tmp/_v17_harden.json"))
    store._items.clear(); store.add(inst)
    w.store = store
    w.render()
    from tests.test_service_installer import _flatten_text
    text = _flatten_text(w.body)
    assert "fail2ban" in text                      # instance card renders
    # The bulk-action bar is present: a Row of 4 TextButtons with on_click.
    assert _has_bulk_bar(w.body)


def _has_bulk_bar(ctrl) -> bool:
    """True if a Row of >=4 on_click TextButtons (the bulk bar) is in the tree."""
    import flet as ft
    if isinstance(ctrl, ft.Row) and len(ctrl.controls) >= 4 \
            and all(getattr(c, "on_click", None) is not None for c in ctrl.controls[:4]) \
            and all(type(c).__name__ == "TextButton" for c in ctrl.controls[:4]):
        return True
    children = getattr(ctrl, "controls", None) or getattr(ctrl, "content", None)
    if isinstance(children, list):
        return any(_has_bulk_bar(c) for c in children)
    if children is not None:
        return _has_bulk_bar(children)
    return False


@pytest.mark.parametrize("page_name", [
    "certificates", "dns", "profiles", "onboarding", "statuspage",
])
def test_manager_pages_build(page_name):
    import importlib
    mod = importlib.import_module(f"ui.pages.{page_name}")
    fn = getattr(mod, f"{page_name if page_name != 'statuspage' else 'statuspage'}_page")
    if page_name == "statuspage":
        fn = mod.statuspage_page
    elif page_name == "onboarding":
        fn = mod.onboarding_page
    ctx = _StubCtx()
    ctrl = fn(ctx)
    assert ctrl is not None
    # the control has some content (not an empty container)
    assert _count_text(ctrl) > 0


def _count_text(ctrl):
    n = 0
    val = getattr(ctrl, "value", None)
    if isinstance(val, str) and val:
        n += 1
    for attr in ("content", "controls", "children", "title"):
        ch = getattr(ctrl, attr, None)
        if isinstance(ch, (list, tuple)):
            for c in ch:
                n += _count_text(c)
        elif ch is not None:
            n += _count_text(ch)
    return n
