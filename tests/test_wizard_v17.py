"""Tests for v1.7 wizard additions: HTTP health probe + bulk instance ops."""
from __future__ import annotations

import asyncio

import flet as ft
import pytest

from services import selfhosted as SH
from services.runner import Step
from services.service_installer import (Instance, InstanceStore, http_probe_cmd,
                                        new_instance_id, substitute)
from ui.components.installer_wizard import InstallerWizard


# ---- stub context (minimal surface the wizard touches) ----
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


class _StubStore:
    data = _StubStoreData()


class _StubPage:
    def __init__(self):
        self.dialogs = []
        self._width = 400
    def update(self): pass
    def show_dialog(self, d): self.dialogs.append(d)
    def pop_dialog(self):
        if self.dialogs: self.dialogs.pop()
    def run_task(self, fn, *a, **k): pass
    @property
    def width(self): return self._width


class _StubCtx:
    def __init__(self):
        self.store = _StubStore()
        self.active = _StubActive()
        self.ssh = _StubSSH()
        self.page = _StubPage()
    async def safe_run(self, cmd, timeout=30, sudo=False, input_text=None):
        from core.ssh_client import RunResult
        return RunResult(stdout="active", stderr="", exit_code=0)
    async def safe_confirm(self, title, detail=""): return False
    async def run_privileged(self, cmd, timeout=60, input_text=None, log_as=None):
        from core.ssh_client import RunResult
        return RunResult(stdout="ok", stderr="", exit_code=0)
    async def ask_yes_no(self, title, body, yes="Yes"): return True
    async def ask_typed(self, title, body, word): return False
    async def open_url(self, url): pass


def _wizard():
    ctx = _StubCtx()
    w = InstallerWizard(ctx, "selfhosted", "Self-Hosted Apps", SH.CATALOG, SH, icon=ft.Icons.APPS)
    w.store = InstanceStore(path=ctx.store.data and __import__("pathlib").Path("/tmp/_v17_inst.json"))
    w.store._items.clear(); w.store.save()
    return w, ctx


# ---- http_probe_cmd (pure) ----

def test_http_probe_cmd_targets_localhost_and_prints_code():
    cmd = http_probe_cmd(8080)
    assert "curl" in cmd
    assert "127.0.0.1:8080" in cmd
    assert "http_code" in cmd
    assert "--max-time 4" in cmd


# ---- http_probe flag on the catalog ----

def test_selfhosted_web_apps_have_http_probe_databases_dont():
    web = [e for e in SH.CATALOG if e.category != "Database"]
    dbs = [e for e in SH.CATALOG if e.category == "Database"]
    assert web, "no web apps in catalog"
    assert all(e.http_probe for e in web), "a web app is missing http_probe"
    assert dbs, "no database entries to test"
    assert not any(e.http_probe for e in dbs), "a database has http_probe set"


# ---- _http_row color logic ----

@pytest.mark.parametrize("code,expected", [
    ("200", ft.Colors.GREEN), ("204", ft.Colors.GREEN),
    ("301", ft.Colors.AMBER), ("404", ft.Colors.AMBER),
    ("500", ft.Colors.RED), ("503", ft.Colors.RED),
    ("000", ft.Colors.RED), ("", ft.Colors.GREY),
])
def test_http_row_color_by_status(code, expected):
    w, _ = _wizard()
    row = w._http_row(code)
    # the second child is the code Text with its color set
    code_text = row.controls[1]
    assert code_text.color == expected


# ---- _bulk_steps (pure step building) ----

def _web_inst():
    e = next(e for e in SH.CATALOG if e.category != "Database" and e.start_cmd)
    return Instance(id=new_instance_id(e.id), catalog_id=e.id, tool="selfhosted",
                    name="my " + e.name, install_path="/opt/takvps-apps/" + e.id,
                    ports=e.ports[:1] or [80], connection_id="conn-test")


def test_bulk_stop_one_step_per_instance_with_stop_cmd():
    w, _ = _wizard()
    inst = _web_inst()
    steps = w._bulk_steps("stop", [inst])
    assert len(steps) == 1
    assert isinstance(steps[0], Step)
    entry = SH.by_id(inst.catalog_id)
    assert substitute(entry.stop_cmd, inst) in steps[0].cmd or steps[0].cmd in substitute(entry.stop_cmd, inst)


def test_bulk_restart_emits_stop_then_start():
    w, _ = _wizard()
    inst = _web_inst()
    steps = w._bulk_steps("restart", [inst])
    assert len(steps) == 2
    assert "Stop" in steps[0].name and "Start" in steps[1].name
    assert steps[0].ignore_failure is True   # stop must not abort the restart


def test_bulk_update_replays_install_steps_substituted():
    w, _ = _wizard()
    inst = _web_inst()
    entry = SH.by_id(inst.catalog_id)
    steps = w._bulk_steps("update", [inst])
    assert len(steps) == len(entry.install_steps)
    # no literal {port} should remain after substitution
    assert all("{port}" not in s.cmd for s in steps)


def test_bulk_backup_makes_a_tar_step_per_instance():
    w, _ = _wizard()
    inst = _web_inst()
    steps = w._bulk_steps("backup", [inst])
    assert len(steps) == 1
    assert "tar -czf" in steps[0].cmd
    assert steps[0].name == f"Backup {inst.name}"   # backs up the right instance
    assert steps[0].sudo is True


def test_bulk_steps_empty_when_no_instances():
    w, _ = _wizard()
    assert w._bulk_steps("restart", []) == []


def test_bulk_bar_renders_four_buttons():
    w, _ = _wizard()
    bar = w._bulk_bar([_web_inst()])
    # Flet 1.x TextButton stores its label in .content (a str when positional).
    labels = " ".join(str(getattr(c, "content", "") or "") for c in bar.controls)
    assert "Restart all" in labels and "Stop all" in labels
    assert "Update all" in labels and "Back up all" in labels
    assert len(bar.controls) == 4
