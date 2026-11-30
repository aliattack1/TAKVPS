"""Reproduce the installer wizard rendering and inspect the control tree.
Confirms: body is a bounded ListView; catalog grids are Row(wrap=True)
with fixed-width tiles; NO GridView (scrollable) nested in the ListView."""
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


class StubPage:
    def __init__(self):
        self.width = 360
        self.dialogs = []
    def update(self): pass
    def show_dialog(self, d): self.dialogs.append(d)
    def pop_dialog(self):
        if self.dialogs: self.dialogs.pop()
    def run_task(self, fn, *a, **k): pass


class StubCtx:
    def __init__(self):
        self.store = StubStore()
        self.active = StubActive()
        self.ssh = StubSSH()
        self.page = StubPage()
    async def safe_run(self, cmd, timeout=30, sudo=False, input_text=None):
        from core.ssh_client import RunResult
        return RunResult(stdout="active", stderr="", exit_code=0)
    async def safe_confirm(self, title, detail=""): return False
    async def run_privileged(self, cmd, timeout=60, input_text=None, log_as=None):
        from core.ssh_client import RunResult
        return RunResult(stdout="ok", stderr="", exit_code=0)
    async def ask_typed(self, title, body, word): return False
    async def open_url(self, url): pass


ctx = StubCtx()
w = InstallerWizard(ctx, "game_servers", "Game Servers",
                    game_servers.CATALOG, game_servers, icon=ft.Icons.SPORTS_ESPORTS)
w.render()

body = w.body
print(f"body type: {type(body).__name__}  (expect ListView)")
print(f"  body.expand = {body.expand}  (expect True — bounded by parent Column)")
print()

rows = [c for c in body.controls if isinstance(c, ft.Row) and getattr(c, "wrap", False)]
grids = [c for c in body.controls if isinstance(c, ft.GridView)]
print(f"catalog grids (Row wrap=True): {len(rows)}  (expect one per category)")
print(f"nested GridViews (scrollable) in body: {len(grids)}  (expect 0 — THE BUG FIX)")
print()

if rows:
    g = rows[0]
    print(f"first catalog Row: wrap={g.wrap} spacing={g.spacing} run_spacing={g.run_spacing}")
    print(f"  tiles: {len(g.controls)}")
    if g.controls:
        t = g.controls[0]
        print(f"  tile[0]: {type(t).__name__} width={t.width} bgcolor={t.bgcolor} "
              f"border_radius={t.border_radius} on_click set={bool(t.on_click)}")
        col = t.content
        print(f"  tile content: {type(col).__name__} with {len(col.controls)} children:")
        for i, ch in enumerate(col.controls):
            cname = type(ch).__name__
            extra = ""
            if isinstance(ch, ft.Row):
                extra = f" children={len(ch.controls)}"
            elif isinstance(ch, ft.Text):
                extra = f" text={ch.value!r:.30}"
            elif isinstance(ch, ft.Icon):
                extra = f" icon={ch.name} size={ch.size}"
            elif isinstance(ch, ft.Container):
                extra = f" height={ch.height}"
            print(f"    [{i}] {cname}{extra}")

W = 360 - 24
tile_w = 155
sp = 12
cols = (W + sp) // (tile_w + sp)
print()
print(f"responsive check on 360px screen: avail={W}dp, tile={tile_w}dp, spacing={sp}dp")
print(f"  -> {cols} columns per row")
