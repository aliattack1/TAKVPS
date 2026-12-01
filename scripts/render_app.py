"""Render the installer wizard in a real Flet app (web mode) so we can
screenshot it with a headless browser and SEE the 'gray blank oversized'
element. Entry point is ft.run (Flet 1.1.4 renamed ft.app -> ft.run)."""
import asyncio
import sys
sys.path.insert(0, "/home/z/my-project")

import flet as ft
from services import game_servers
from ui.components.installer_wizard import InstallerWizard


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


async def main(page: ft.Page):
    page.title = "Wizard render"
    page.window.width = 412
    page.window.height = 844
    ctx = StubCtx(page)
    w = InstallerWizard(ctx, "game_servers", "Game Servers",
                        game_servers.CATALOG, game_servers,
                        icon=ft.Icons.SPORTS_ESPORTS)
    # Render in connected state (skip load() to avoid async SSH stubs).
    w.render()
    page.add(w.control)
    # Auto-open the detail dialog for the first catalog entry to verify the
    # dialog body (Screenshot 1 bug) renders content, not a gray block.
    w._open_detail(game_servers.CATALOG[0])
    page.update()


ft.run(main, view=ft.AppView.FLET_APP_WEB, host="127.0.0.1",
        port=8738, no_cdn=True)
