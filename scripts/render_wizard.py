"""Render the installer wizard in a real Flet desktop window under Xvfb,
then screenshot it to VISUALLY confirm the catalog tiles render (not gray
blank oversized). Run with: xvfb-run -a python scripts/render_wizard.py"""
import sys
sys.path.insert(0, "/home/z/my-project")

import flet as ft
from services import game_servers
from ui.components.installer_wizard import wizard_page
from ui.context import AppContext


class StubStatus:
    value = "connected"


class StubSSH:
    status = StubStatus()


class StubActive:
    id = "conn-x"
    name = "srv"


class StubStoreData:
    language = "en"


class StubStore:
    data = StubStoreData()


class StubPage(ft.Page):
    pass


class StubCtx:
    def __init__(self, page):
        self.store = StubStore()
        self.active = StubActive()
        self.ssh = StubSSH()
        self.page = page
    async def safe_run(self, cmd, timeout=30, sudo=False, input_text=None):
        from core.ssh_client import RunResult
        return RunResult(stdout="active", stderr="", exit_code=0)
    async def safe_confirm(self, title, detail=""): return False
    async def run_privileged(self, cmd, timeout=60, input_text=None, log_as=None):
        from core.ssh_client import RunResult
        return RunResult(stdout="ok", stderr="", exit_code=0)
    async def ask_typed(self, title, body, word): return False
    async def open_url(self, url): pass


def main(page: ft.Page):
    page.title = "Wizard render test"
    page.window.width = 390
    page.window.height = 780
    ctx = StubCtx(page)
    ctrl = wizard_page(ctx, "game_servers", "Game Servers",
                       game_servers.CATALOG, game_servers,
                       icon=ft.Icons.SPORTS_ESPORTS)
    page.add(ctrl)


ft.app(target=main)
