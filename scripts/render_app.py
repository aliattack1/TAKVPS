"""Render the installer wizard in a real Flet app (web mode) so we can
screenshot it with a headless browser and verify the Manage dialog
(Status / Config / Content sections) renders real controls, not gray
blocks. Entry point is ft.run (Flet 1.1.4 renamed ft.app -> ft.run)."""
import sys
sys.path.insert(0, "/home/z/my-project")

import flet as ft
from services import game_servers
from services.service_installer import Instance
from ui.components.installer_wizard import InstallerWizard


class StubStatus:
    value = "connected"


class StubSSH:
    status = StubStatus()

    async def read_file(self, path, max_bytes=2_000_000):
        return b""                       # no remote file -> form keeps defaults

    async def write_file(self, path, data, keep_perms=True):
        return None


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
        # `ls -1 <dir>` for content lists -> empty (no files installed yet).
        return RunResult(stdout="", stderr="", exit_code=0)

    async def safe_confirm(self, title, detail=""): return False

    async def run_privileged(self, cmd, timeout=60, input_text=None, log_as=None):
        from core.ssh_client import RunResult
        return RunResult(stdout="ok", stderr="", exit_code=0)

    async def ask_typed(self, title, body, word): return False

    async def open_url(self, url): pass

    def open_editor(self, path): pass    # no-op in the render harness


async def main(page: ft.Page):
    page.title = "Selfhosted catalog render"
    page.window.width = 412
    page.window.height = 1000
    ctx = StubCtx(page)
    # Render the self-hosted apps wizard (94 entries, incl. 12 new + a new
    # "Database" category) to verify the new tiles render (not gray).
    from services import selfhosted
    w = InstallerWizard(ctx, "selfhosted", "Self-Hosted Apps",
                        selfhosted.CATALOG, selfhosted,
                        icon=ft.Icons.APPS)
    w.render()
    page.add(w.control)
    page.update()


ft.run(main, view=ft.AppView.FLET_APP_WEB, host="127.0.0.1",
        port=8739, no_cdn=True)
